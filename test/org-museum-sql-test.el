;;; org-museum-sql-test.el --- SQL authoring and publishing -*- lexical-binding: t; -*-
(require 'ert)
(require 'org-museum-source-sync)

(defun museum-test--sql-menu (&rest answers)
  (cl-letf (((symbol-function 'completing-read)
             (lambda (&rest _) (or (pop answers) (ert-fail "Unexpected prompt")))))
    (call-interactively #'org-museum-interactive)))

(ert-deftest museum-sql-menu-roundtrip ()
  (with-temp-buffer
    (org-mode)
    (insert "* 示例\n#+name: example\n  #+BEGIN_SRC DuckDB :exports code :db test.db\n  SELECT 'x';\n  #+END_SRC\n")
    (search-backward "SELECT")
    (let ((original (buffer-string)))
      (museum-test--sql-menu "仅展示，关闭运行")
      (should (looking-at "SELECT"))
      (should (equal '(1 1 nil) (org-museum-sql--scan)))
      (museum-test--sql-menu "选择样例数据" "fiat")
      (museum-test--sql-menu "预期主键冲突")
      (should (string-search ":db test.db :run no :dataset fiat :expect-error duplicate-key" (buffer-string)))
      (let ((html (org-museum-pipeline--sql-controls
                   (lambda (&rest _) "<pre></pre>") (org-element-at-point) nil nil)))
        (should (equal html "<pre data-museum-run=\"no\"></pre>")))
      (museum-test--sql-menu "启用网页运行")
      (museum-test--sql-menu "选择样例数据" "自动")
      (museum-test--sql-menu "取消预期错误")
      (should (equal original (buffer-string))))))

(ert-deftest museum-sql-no-babel-or-other-language ()
  (with-temp-buffer
    (org-mode)
    (insert "#+begin_src python :run wrong\npass\n#+end_src\n#+begin_src sql :var x=(error) :run no\nATTACH 'a';\n#+end_src\n")
    (goto-char (point-min))
    (should-error (org-museum-sql) :type 'user-error)
    (cl-letf (((symbol-function 'org-babel-execute-src-block) (lambda (&rest _) (ert-fail "Executed"))))
      (should (equal '(1 1 nil) (org-museum-sql--scan))))))

(ert-deftest museum-sql-check-jumps-to-invalid-header ()
  (with-temp-buffer
    (org-mode)
    (insert "#+begin_src sql\n-- sample\nINSTALL excel;\n#+end_src\n#+name: bad\n#+begin_src sql :dataset wrong\nSELECT 1;\n#+end_src\n")
    (let ((before (buffer-string)))
      (should (equal '(warning error) (mapcar #'cadr (org-museum-sql-check))))
      (should (= 6 (line-number-at-pos)))
      (should (equal before (buffer-string))))))

(ert-deftest museum-sql-shared-export-validation ()
  (dolist (args '(":run" ":run maybe" ":run no :run yes" ":dataset xxx"
                  ":dataset fiat :dataset orders" ":expect-error unknown"))
    (with-temp-buffer
      (org-mode)
      (insert "#+begin_src sql " args "\nSELECT 1;\n#+end_src\n")
      (goto-char (point-min))
      (should (eq 'error (cadr (car (nth 2 (org-museum-sql--scan))))))
      (should-error (org-museum-pipeline--sql-controls
                     (lambda (&rest _) "<pre></pre>") (org-element-at-point) nil nil)
                    :type 'user-error))))

(ert-deftest museum-sql-selected-preflight ()
  (let* ((org-museum-source-sync-root (make-temp-file "museum-sql" t))
         (org-museum-source-sync--root org-museum-source-sync-root)
         (org-museum-source-sync--selected '("notes/demo.org"))
         (org-museum-source-sync--review '((files . (((path . "notes/demo.org") (digest . "abc") (action . "edit"))))))
         (file (expand-file-name "notes/demo.org" org-museum-source-sync-root)))
    (unwind-protect
        (progn
          (make-directory (file-name-directory file))
          (with-temp-file file (insert "#+begin_src sql :run wrong\nSELECT 1;\n#+end_src\n"))
          (cl-letf (((symbol-function 'yes-or-no-p) (lambda (&rest _) (ert-fail "Asked before check"))))
            (should-error (org-museum-source-sync--submit) :type 'user-error))
          (should (equal "" (org-museum-source-sync--sql-summary
                             '(((path . "notes/demo.org") (action . "delete"))))))
          (with-temp-file file (insert "#+begin_src sql\nSET threads=1;\n#+end_src\n"))
          (let (prompt)
            (cl-letf (((symbol-function 'yes-or-no-p) (lambda (p &rest _) (setq prompt p) nil)))
              (org-museum-source-sync--submit))
            (should (string-search "notes/demo.org:1" prompt))))
      (delete-directory org-museum-source-sync-root t))))

(ert-deftest museum-sql-embedded-options-and-block-edges ()
  (with-temp-buffer
    (org-mode)
    (insert "#+name: keep\n#+begin_src sql :var x=(list :run no ) :var y=\" :run no \" :exports code\nSELECT 1;\n#+end_src\n\n* Next\n")
    (goto-char 1)
    (should-not (org-museum-sql--at-point))
    (search-forward "SELECT")
    (let ((before (buffer-string)))
      (should (equal '(1 0 nil) (org-museum-sql--scan)))
      (museum-test--sql-menu "仅展示，关闭运行")
      (should (equal '(1 1 nil) (org-museum-sql--scan)))
      (museum-test--sql-menu "启用网页运行")
      (should (equal before (buffer-string))))
    (forward-line 2)
    (should-not (org-museum-sql--at-point))))

(ert-deftest museum-sql-excluded-subtrees ()
  (with-temp-buffer
    (org-mode)
    (insert "* COMMENT Old\n#+begin_src sql :run invalid\nSELECT 1;\n#+end_src\n* Old :noexport:\n** Nested\n#+begin_src sql :dataset unknown\nSELECT 1;\n#+end_src\n")
    (should (equal '(0 0 nil) (org-museum-sql--scan)))))
