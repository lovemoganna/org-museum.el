;;; org-museum-source-sync.el --- Local checks and explicit publishing -*- lexical-binding: t; -*-
(require 'json)
(require 'cl-lib)
(require 'tabulated-list)
(require 'org-museum-pipeline)
(require 'org-museum-interactive)

(defgroup org-museum-source-sync nil "Review source notes before publishing." :group 'org-museum)
(defcustom org-museum-source-sync-root nil "Org-notes Git checkout." :type 'directory)
(defcustom org-museum-source-sync-python "python" "Python executable." :type 'string)
(defcustom org-museum-source-sync-delay 2 "Idle seconds before a local check." :type 'number)
(defcustom org-museum-source-sync-script
  (expand-file-name "tools/museum_pipeline.py" (file-name-directory (or load-file-name buffer-file-name)))
  "Shared source validator and synchronizer." :type 'file)
(defvar org-museum-source-sync--timer nil)
(defvar org-museum-source-sync--pending nil)
(defvar org-museum-source-sync--process nil)
(defvar org-museum-source-sync--checker nil)
(defvar-local org-museum-source-sync--review nil)
(defvar-local org-museum-source-sync--selected nil)
(defvar-local org-museum-source-sync--root nil)

(defun org-museum-source-sync--managed-p (file)
  (and org-museum-source-sync-root file
       (not (file-remote-p file)) (not (file-symlink-p file))
       (cl-some (lambda (name)
                  (file-in-directory-p file (expand-file-name name org-museum-source-sync-root)))
                '("notes" "note-assets"))))

(defun org-museum-source-sync--command (&rest args)
  (append (list org-museum-source-sync-python "-X" "utf8" org-museum-source-sync-script
                "--root" (expand-file-name org-museum-source-sync-root)) args))

(defun org-museum-source-sync--read ()
  (goto-char (point-min))
  (let ((json-object-type 'alist) (json-array-type 'list))
    (condition-case nil (json-read)
      (error (user-error "未收到有效结果，请检查 Python 和发布脚本")))))

(defun org-museum-source-sync--saved ()
  (when (org-museum-source-sync--managed-p buffer-file-name)
    (cl-pushnew (file-relative-name buffer-file-name org-museum-source-sync-root)
                org-museum-source-sync--pending :test #'equal)
    (when (timerp org-museum-source-sync--timer) (cancel-timer org-museum-source-sync--timer))
    (setq org-museum-source-sync--timer
          (run-at-time org-museum-source-sync-delay nil #'org-museum-source-sync--check))))

(defun org-museum-source-sync--check ()
  (setq org-museum-source-sync--timer nil)
  (when (and org-museum-source-sync--pending
             (not (process-live-p org-museum-source-sync--checker)))
    (let ((buffer (generate-new-buffer " *Museum local check*")))
      (setq org-museum-source-sync--checker
            (make-process
             :name "museum-check" :buffer buffer :noquery t :coding 'utf-8-unix
             :command (apply #'org-museum-source-sync--command "check"
                             (cl-loop for path in org-museum-source-sync--pending
                                      append (list "--file" path)))
             :sentinel
             (lambda (proc _)
               (when (memq (process-status proc) '(exit signal))
                 (unwind-protect
                     (unless (zerop (process-exit-status proc))
                       (message "已保存在本地，检查未通过：%s"
                                (with-current-buffer buffer
                                  (alist-get 'error (org-museum-source-sync--read)))))
                   (kill-buffer buffer)
                   (unless (timerp org-museum-source-sync--timer)
                     (org-museum-source-sync--check)))))))
      (setq org-museum-source-sync--pending nil))))

(defun org-museum-source-sync--row ()
  (or (cl-find (tabulated-list-get-id) (alist-get 'files org-museum-source-sync--review)
               :key (lambda (row) (alist-get 'path row)) :test #'equal)
      (user-error "请移动到文件行")))

(defun org-museum-source-sync--render ()
  (setq tabulated-list-entries
        (cl-loop for row in (alist-get 'files org-museum-source-sync--review)
                 for path = (alist-get 'path row)
                 collect (list path (vector
                    (if (member path org-museum-source-sync--selected) "[x]" "[ ]")
                    (pcase (alist-get 'action row) ("delete" "删除") ("add" "新增") (_ "修改"))
                    (number-to-string (alist-get 'size row)) (alist-get 'title row) path))))
  (tabulated-list-print t))

(defun org-museum-source-sync--toggle ()
  (interactive)
  (let ((path (alist-get 'path (org-museum-source-sync--row))))
    (if (member path org-museum-source-sync--selected)
        (setq org-museum-source-sync--selected (delete path org-museum-source-sync--selected))
      (push path org-museum-source-sync--selected)))
  (org-museum-source-sync--render))

(defun org-museum-source-sync--diff ()
  (interactive)
  (let* ((row (org-museum-source-sync--row))
         (diff (alist-get 'diff row))
         (buffer (get-buffer-create "*Museum 差异*")))
    (with-current-buffer buffer
      (let ((inhibit-read-only t))
        (erase-buffer)
        (insert (if (equal diff "")
                    (format "%s\n%s bytes\n%s" (alist-get 'path row)
                            (alist-get 'size row) (alist-get 'digest row)) diff))
        (goto-char (point-min))
        (diff-mode)
        (setq buffer-read-only t)))
    (display-buffer buffer)))

(defun org-museum-source-sync--sql-summary (rows)
  "Check the selected on-disk sources before the existing publish confirmation."
  (let ((total 0) (disabled 0) warnings)
    (dolist (row rows)
      (let ((name (alist-get 'path row)))
        (when (and (string-prefix-p "notes/" name) (string-suffix-p ".org" name)
                   (not (equal (alist-get 'action row) "delete")))
          (let ((file (expand-file-name name org-museum-source-sync-root)))
            (unless (org-museum-source-sync--managed-p file)
              (user-error "请重新打开发布清单"))
            (with-temp-buffer
              (insert-file-contents file)
              (delay-mode-hooks (org-mode))
              (pcase-let ((`(,count ,off ,issues) (org-museum-sql--scan)))
                (cl-incf total count)
                (cl-incf disabled off)
                (dolist (issue issues)
                  (let ((detail (format "%s:%d  %s" name (car issue) (nth 2 issue))))
                    (if (eq (cadr issue) 'error)
                        (user-error "%s。请在笔记中运行 M-x org-museum-sql-check" detail)
                      (push detail warnings))))))))))
    (if (zerop total) ""
      (concat (format "SQL %d 块，其中 %d 块仅展示。确认后先在本机试运行新增或修改的网页 SQL，失败不推送。 " total disabled)
              (when warnings (format "\n%s\n" (string-join (nreverse warnings) "\n")))))))

(defun org-museum-source-sync--submit ()
  (interactive)
  (when (process-live-p org-museum-source-sync--process) (user-error "已有发布任务"))
  (unless (and org-museum-source-sync--selected
               (equal org-museum-source-sync--root org-museum-source-sync-root))
    (user-error "请选择文件或重新打开发布清单"))
  (let* ((rows (cl-remove-if-not
                (lambda (row) (member (alist-get 'path row) org-museum-source-sync--selected))
                (alist-get 'files org-museum-source-sync--review)))
         (payload (json-encode
                   (list (cons 'base (alist-get 'base org-museum-source-sync--review))
                         (cons 'files (vconcat (mapcar (lambda (row) (list (assq 'path row)
                                                                          (assq 'digest row))) rows))))))
         (deletions (cl-count "delete" rows :key (lambda (row) (alist-get 'action row)) :test #'equal)))
    (dolist (row rows)
      (let ((buf (find-buffer-visiting (expand-file-name (alist-get 'path row) org-museum-source-sync-root))))
        (when (and buf (buffer-modified-p buf)) (user-error "有未保存的选中内容，请保存后重新预览"))))
    (when (yes-or-no-p (format "%s公开推送所选 %d 个文件至 main（含 %d 项删除），触发网站发布？ "
                               (org-museum-source-sync--sql-summary rows) (length rows) deletions))
      (let ((buffer (generate-new-buffer " *Museum publish*")))
        (setq org-museum-source-sync--process
              (make-process
               :name "museum-publish" :buffer buffer :connection-type 'pipe
               :coding 'utf-8-unix :command (org-museum-source-sync--command
                                           "sync" "--selection" "-" "--check-sql" "--emacs"
                                           (expand-file-name (if (eq system-type 'windows-nt) "emacs.exe" invocation-name)
                                                             invocation-directory))
               :sentinel
               (lambda (proc _)
                 (when (memq (process-status proc) '(exit signal))
                   (unwind-protect
                       (let ((result (with-current-buffer buffer (org-museum-source-sync--read))))
                         (if (zerop (process-exit-status proc))
                             (message "已验证 %d 个变动的 SQL 块，已推送 %s，等待 Actions 核验"
                                      (or (alist-get 'sqlChecked result) 0) (alist-get 'commit result))
                           (message "请重新检查发布范围：%s" (alist-get 'error result))))
                     (kill-buffer buffer))))))
        (process-send-string org-museum-source-sync--process payload)
        (process-send-eof org-museum-source-sync--process)
        (setq org-museum-source-sync--selected nil)
        (org-museum-source-sync--render)
        (message "正在校验并提交已确认的快照…")))))

(define-derived-mode org-museum-source-review-mode tabulated-list-mode "Museum 发布"
  "SPC 勾选，RET 查看差异，C-c C-c 确认提交，q 离开。"
  (setq tabulated-list-format [("选" 4) ("操作" 6) ("字节" 10) ("标题" 34) ("源文件" 0)]
        tabulated-list-padding 1)
  (local-set-key (kbd "SPC") #'org-museum-source-sync--toggle)
  (local-set-key (kbd "RET") #'org-museum-source-sync--diff)
  (local-set-key (kbd "C-c C-c") #'org-museum-source-sync--submit)
  (local-set-key (kbd "g") #'org-museum-source-sync-now)
  (tabulated-list-init-header))

(defun org-museum-source-sync-now ()
  "Open a local publication review. Never push on save or startup."
  (interactive)
  (unless org-museum-source-sync-root (user-error "请配置知识库路径"))
  (let* ((current (when (org-museum-source-sync--managed-p buffer-file-name)
                    (file-relative-name buffer-file-name org-museum-source-sync-root)))
         (cmd (org-museum-source-sync--command "review"))
         (coding-system-for-read 'utf-8-unix)
         (review (with-temp-buffer
                   (apply #'call-process (car cmd) nil t nil (cdr cmd))
                   (org-museum-source-sync--read))))
    (when (alist-get 'error review) (user-error "%s" (alist-get 'error review)))
    (when (get-buffer "*Museum 发布清单*") (kill-buffer "*Museum 发布清单*"))
    (if (not (alist-get 'files review)) (message "没有待发布的文件")
      (pop-to-buffer (get-buffer-create "*Museum 发布清单*"))
      (org-museum-source-review-mode)
      (setq org-museum-source-sync--root org-museum-source-sync-root
            org-museum-source-sync--review review)
      (when (and current (string-prefix-p "notes/" current)
                 (file-exists-p (expand-file-name current org-museum-source-sync-root))
                 (cl-find current (alist-get 'files review)
                          :key (lambda (row) (alist-get 'path row)) :test #'equal))
        (setq org-museum-source-sync--selected (list current)))
      (org-museum-source-sync--render)
      (message "SPC 勾选  RET 差异  g 刷新  C-c C-c 确认发布  q 退出"))))

(define-minor-mode org-museum-source-sync-mode
  "Check saved sources locally. Publish via M-x org-museum-source-sync-now."
  :global t :group 'org-museum-source-sync
  (when (timerp org-museum-source-sync--timer) (cancel-timer org-museum-source-sync--timer))
  (setq org-museum-source-sync--timer nil org-museum-source-sync--pending nil)
  (remove-hook 'after-save-hook #'org-museum-source-sync--saved)
  (when org-museum-source-sync-mode
    (unless (and org-museum-source-sync-root
                 (file-exists-p (expand-file-name "museum.json" org-museum-source-sync-root)))
      (setq org-museum-source-sync-mode nil)
      (user-error "请配置知识库路径"))
    (add-hook 'after-save-hook #'org-museum-source-sync--saved)))
(provide 'org-museum-source-sync)
;;; org-museum-source-sync.el ends here
