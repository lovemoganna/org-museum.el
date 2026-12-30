;;; org-museum-pipeline.el --- Headless source publishing -*- lexical-binding: t; -*-

;; Run in a separate Emacs process.  Legacy HTML is never re-exported.
(require 'org-museum)

(defvar org-museum-pipeline--legacy nil)
(defvar org-museum-pipeline--paths nil)
(defvar org-museum-pipeline--page-paths nil)
(defvar org-museum-pipeline--outputs nil)
(defvar org-museum-pipeline--aliases nil)

(defun org-museum-pipeline--alias-index (original pages)
  "Reuse the immutable staged source aliases until legacy pages are added."
  (let ((entry (gethash pages org-museum-pipeline--aliases)))
    (unless (eql (car-safe entry) (hash-table-count pages))
      (setq entry (cons (hash-table-count pages) (funcall original pages)))
      (puthash pages entry org-museum-pipeline--aliases))
    (cdr entry)))

(defun org-museum-pipeline--find-page (original path pages)
  "Resolve exact staged PATHs without a filesystem scan of PAGES.
The batch exporter only adds entries to its index.  Keep the original
file identity check for aliases, relative names and misses."
  (let ((entry (gethash pages org-museum-pipeline--page-paths)))
    (unless (eql (car-safe entry) (hash-table-count pages))
      (let ((paths (make-hash-table :test 'equal)))
        (maphash (lambda (_ page)
                   (puthash (org-museum-page-path page) page paths))
                 pages)
        (setq entry (cons (hash-table-count pages) paths))
        (puthash pages entry org-museum-pipeline--page-paths)))
    (or (and (file-name-absolute-p path) (gethash path (cdr entry)))
        (funcall original path pages))))

(defun org-museum-pipeline--skip-attachment (original path pages)
  "Skip page lookup for files copied to the separate staging asset tree.
The validated, disposable note-assets directory contains no indexed pages."
  (unless (and (file-name-absolute-p path)
               (string-prefix-p (expand-file-name "note-assets/" org-museum-root-dir)
                                (expand-file-name path)))
    (funcall original path pages)))

(defun org-museum-pipeline--merge-index (&rest _)
  "Add preserved published pages to the source index."
  (dolist (record org-museum-pipeline--legacy)
    (let* ((id (alist-get 'id record))
           (path (alist-get 'sourcePath record))
           (date (or (alist-get 'modifiedDate record) "1970-01-01"))
           (time (float-time (date-to-time (concat date "T12:00:00Z"))))
           (page (make-org-museum-page
                  :id id :title (alist-get 'title record) :path path
                  :category (or (alist-get 'category record) "uncategorized")
                  :tags (alist-get 'tags record) :created time :modified time
                  :date-source 'org-date :status "published"
                  :description (alist-get 'description record))))
      (org-museum--index-register-page org-museum--index page)))
  (org-museum--scan-resolve-links org-museum--index))

(defun org-museum-pipeline--filename (original file)
  "Resolve preserved FILE to its original HTML location."
  (let ((key (expand-file-name file)))
    (or (gethash key org-museum-pipeline--paths)
        (gethash key org-museum-pipeline--outputs)
        (puthash key (funcall original file) org-museum-pipeline--outputs))))

(defun org-museum-pipeline--export-page (original file &rest args)
  "Keep preserved legacy HTML byte-for-byte."
  (if-let* ((html (gethash (expand-file-name file) org-museum-pipeline--paths)))
      html
    (apply original file args)))

(defun org-museum-pipeline--sql-controls (original block contents info)
  "Forward literal SQL headers without invoking Babel."
  (let ((output (funcall original block contents info)))
    (if (not (member (downcase (or (org-element-property :language block) ""))
                     '("sql" "duckdb")))
        output
      (let ((args (split-string (or (org-element-property :parameters block) "")))
            dataset run expected-error)
        (while args
          (pcase (pop args)
            (":dataset"
             (when dataset (error "Duplicate :dataset"))
             (setq dataset (pop args))
             (unless (member dataset '("employees" "accounts" "fiat" "students" "customers" "orders"))
               (error "Unknown SQL :dataset %s" dataset)))
            (":expect-error"
             (when expected-error (error "Duplicate :expect-error"))
             (setq expected-error (pop args))
             (unless (equal expected-error "duplicate-key")
               (error "Expected :expect-error duplicate-key")))
            (":run"
             (when run (error "Duplicate :run"))
             (setq run (pop args))
             (unless (member run '("yes" "no")) (error "Expected :run yes or no")))))
        (if (or dataset expected-error (equal run "no"))
            (replace-regexp-in-string
             "<pre[^>]*>"
             (lambda (tag)
               (concat (substring tag 0 -1)
                       (if (equal run "no") " data-museum-run=\"no\">"
                         (concat (when dataset (format " data-museum-dataset=\"%s\"" dataset))
                                 (when expected-error " data-museum-expect-error=\"duplicate-key\"")
                                 ">"))))
             output t t)
          output)))))

(defun org-museum-pipeline-build (root output legacy-file)
  "Build ROOT source notes into OUTPUT, merging LEGACY-FILE metadata.
ROOT is a disposable build directory; OUTPUT already contains legacy files.
Code blocks are not evaluated.  Only this process receives the adapters."
  (setq org-museum-root-dir (file-name-as-directory (expand-file-name root))
        org-museum-pages-subdir "notes"
        org-museum-scan-dir "notes"
        org-museum-scan-excluded-directories '("_legacy")
        org-museum-shared-export-dir (expand-file-name output)
        org-museum-export-dir (expand-file-name "pages/collected" output)
        org-museum-open-browser-after-export nil
        org-museum-clean-stale-html-on-full-export nil
        org-museum-pipeline--paths (make-hash-table :test 'equal))
  (setq org-museum-pipeline--legacy
        (when (file-exists-p legacy-file)
          (let ((json-array-type 'list) (json-object-type 'alist))
            (json-read-file legacy-file))))
  (dolist (record org-museum-pipeline--legacy)
    (puthash (expand-file-name (alist-get 'sourcePath record))
             (expand-file-name (alist-get 'href record) output)
             org-museum-pipeline--paths))
  (setq org-museum-pipeline--page-paths (make-hash-table :test 'eq)
        org-museum-pipeline--outputs (make-hash-table :test 'equal)
        org-museum-pipeline--aliases (make-hash-table :test 'eq))
  (advice-add 'org-html-src-block :around #'org-museum-pipeline--sql-controls)
  (advice-add 'org-museum--build-page-id-aliases :around #'org-museum-pipeline--alias-index)
  (advice-add 'org-museum--find-page-by-path :around #'org-museum-pipeline--find-page)
  (dolist (lookup '(org-museum--find-page-by-path org-museum--find-page-by-expanded-path))
    (advice-add lookup :around #'org-museum-pipeline--skip-attachment))
  (advice-add 'org-museum-index-build :after #'org-museum-pipeline--merge-index)
  (advice-add 'org-museum--export-filename :around #'org-museum-pipeline--filename)
  (advice-add 'org-museum-export-page :around #'org-museum-pipeline--export-page)
  (unwind-protect
      (let ((gc-cons-threshold (max gc-cons-threshold (* 96 1024 1024)))
            (org-export-use-babel nil)
            (org-confirm-babel-evaluate t)
            (org-export-allow-bind-keywords nil))
        (org-museum--export-all-current))
    (dolist (lookup '(org-museum--find-page-by-path org-museum--find-page-by-expanded-path))
      (advice-remove lookup #'org-museum-pipeline--skip-attachment))
    (advice-remove 'org-museum--find-page-by-path #'org-museum-pipeline--find-page)
    (advice-remove 'org-html-src-block #'org-museum-pipeline--sql-controls)
    (advice-remove 'org-museum--build-page-id-aliases #'org-museum-pipeline--alias-index)
    (setq org-museum-pipeline--page-paths nil
          org-museum-pipeline--outputs nil
          org-museum-pipeline--aliases nil)
    (advice-remove 'org-museum-index-build #'org-museum-pipeline--merge-index)
    (advice-remove 'org-museum--export-filename #'org-museum-pipeline--filename)
    (advice-remove 'org-museum-export-page #'org-museum-pipeline--export-page)))

(defun org-museum-pipeline-batch ()
  "Batch entry; paths arrive through environment variables, never eval text."
  (org-museum-pipeline-build
   (or (getenv "MUSEUM_SOURCE_ROOT") (error "MUSEUM_SOURCE_ROOT is required"))
   (or (getenv "MUSEUM_OUTPUT") (error "MUSEUM_OUTPUT is required"))
   (or (getenv "MUSEUM_LEGACY") (error "MUSEUM_LEGACY is required"))))

(defun org-museum-pipeline--guard-legacy-deploy (&rest _)
  "Refuse a legacy HTML push when the target is owned by Actions."
  (when (and org-museum-publish-directory
             (file-exists-p (expand-file-name "museum.json" org-museum-publish-directory)))
    (let* ((json-object-type 'alist)
           (config (json-read-file (expand-file-name "museum.json" org-museum-publish-directory))))
      (when (equal (alist-get 'publishMode config) "actions")
        (user-error "此知识库由 GitHub Actions 发布；请编辑 notes/，不要推送生成网页")))))

(advice-add 'org-museum-publish-deploy :before #'org-museum-pipeline--guard-legacy-deploy)
(advice-add 'org-museum--publish-deploy-current :before #'org-museum-pipeline--guard-legacy-deploy)
(provide 'org-museum-pipeline)
;;; org-museum-pipeline.el ends here
