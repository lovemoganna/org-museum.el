;;; org-museum-sql.el --- SQL lesson controls without evaluation -*- lexical-binding: t; -*-
(require 'org)
(require 'org-element)
(require 'json)
(require 'ob-core)
(require 'cl-lib)
(require 'subr-x)

(defconst org-museum-sql--options
  '((":run" "yes" "no")
    (":dataset" "employees" "accounts" "fiat" "students" "customers" "orders")
    (":window" "compare")
    (":expect-error" "duplicate-key")))

(defun org-museum-sql--block-p (block)
  (and (eq (org-element-type block) 'src-block)
       (member (downcase (or (org-element-property :language block) "")) '("sql" "duckdb"))))

(defun org-museum-sql--at-point ()
  "Return the SQL block at point, excluding affiliated lines and trailing blanks."
  (let ((block (org-element-at-point)))
    (and (org-museum-sql--block-p block)
         (>= (point) (org-element-property :post-affiliated block))
         (< (point) (save-excursion
                      (goto-char (org-element-property :end block))
                      (skip-chars-backward " \t\r\n")
                      (line-beginning-position 2)))
         block)))

(defun org-museum-sql--fields (block)
  "Return literal Museum options with offsets, ignoring quoted and nested Babel values."
  (let* ((raw (or (org-element-property :parameters block) ""))
         (parts (org-babel-balanced-split (concat "x " raw) '((32 9) . 58)))
         (offset (1- (length (car parts))))
         fields)
    (dolist (part (cdr parts))
      (let* ((tokens (split-string part))
             (key (concat ":" (car tokens)))
             (allowed (cdr (assoc key org-museum-sql--options))))
        (when (equal key ":var")
          (push (list key (string-trim (substring part 3))) fields))
        (when allowed
          (when (assoc key fields) (user-error "SQL 参数 %s 重复" key))
          (unless (and (= (length tokens) 2) (member (cadr tokens) allowed))
            (user-error "SQL 参数 %s 请选择 %s" key (string-join allowed " / ")))
          (push (list key (cadr tokens) offset (1+ (length (string-trim-right part)))) fields)))
      (cl-incf offset (+ 2 (length part))))
    fields))

(defun org-museum-sql--bind (sql vars)
  "Expand exact numeric placeholders only.  Never ask Babel to resolve a value."
  (if (not vars) sql
    (let ((case-fold-search nil) used)
      (when (string-match-p "\\$[a-zA-Z0-9_]*\\$\\|[a-zA-Z0-9_]\\$" sql)
        (user-error "参数请使用独立的 $name，暂不支持美元引号"))
      (prog1
          (replace-regexp-in-string
           "--[^\n]*\\|/\\*\\(?:.\\|\n\\)*?\\*/\\|'\\(?:''\\|[^']\\)*'\\|\"\\(?:\"\"\\|[^\"]\\)*\"\\|\\$[a-zA-Z_][a-zA-Z_0-9]*"
           (lambda (token)
             (if (not (string-prefix-p "$" token))
                 (progn
                   (when (string-match-p "\\$[a-zA-Z_]" token)
                     (user-error "参数不能位于引号或注释内"))
                   token)
               (let* ((key (substring token 1)) (val (cdr (assoc key vars))))
                 (unless val (user-error "未声明 SQL 参数 %s" token))
                 (cl-pushnew key used :test #'equal)
                 (concat "(" val ")"))))
           sql t t)
        (unless (= (length vars) (length used))
          (user-error "请在 SQL 中使用每个 :var 对应的 $name"))))))

(defun org-museum-sql--read (block)
  (let* ((case-fold-search nil)
         (sql (org-element-property :value block))
         (fields (org-museum-sql--fields block))
         (options (mapcar (lambda (field) (cons (car field) (cadr field)))
                          (cl-remove ":var" fields :key #'car :test #'equal)))
         vars)
    ;; Leave unrelated Babel options opaque on display-only or non-parameterized blocks.
    (when (and (assoc ":var" fields) (string-match-p "\\$[a-zA-Z_]" sql)
               (not (equal "no" (cdr (assoc ":run" options)))))
      (when (assoc ":window" options) (user-error "窗口对照暂不支持 :var"))
      (dolist (field fields)
        (when (equal ":var" (car field))
          (let ((spec (cadr field)))
            (unless (string-match
                     "\\`\\([a-zA-Z_][a-zA-Z0-9_]\\{0,31\\}\\)=\\(-?[0-9]\\{1,9\\}\\(?:\\.[0-9]\\{1,6\\}\\)?\\)\\'" spec)
              (user-error "网页参数只支持 :var name=数字（整数最多 9 位，小数最多 6 位）"))
            (let ((name (match-string 1 spec)) (value (match-string 2 spec)))
              (when (assoc name vars) (user-error "变量 %s 重复" name))
              (push (cons name value) vars)))))
      (when (> (length vars) 8) (user-error "每块最多 8 个变量"))
      (org-museum-sql--bind sql vars)
      (push (cons ":vars" (mapconcat (lambda (v) (concat (car v) "=" (cdr v))) vars ",")) options)
      (push (cons ":bindings" vars) options))
    options))

(defun org-museum-sql--set (block key value)
  "Change one literal option on the begin line, keeping other headers and SQL intact."
  (let ((allowed (cdr (assoc key org-museum-sql--options))))
    (unless (and allowed (or (null value) (member value allowed)))
      (user-error "未知 SQL 选项")))
  (save-excursion
    (goto-char (org-element-property :post-affiliated block))
    (end-of-line)
    (skip-chars-backward " \t")
    (let* ((raw (or (org-element-property :parameters block) ""))
           (base (- (point) (length raw)))
           (field (assoc key (org-museum-sql--fields block))))
      (unless (and (>= base (line-beginning-position))
                   (equal raw (buffer-substring-no-properties base (point))))
        (user-error "起始行已变化，请重新选择"))
      (atomic-change-group
        (when field
          (goto-char (+ base (nth 2 field)))
          (unless (and (memq (char-before) '(32 9)) (looking-at (regexp-quote key)))
            (user-error "无法安全定位参数，请检查起始行"))
          (delete-region (1- (point)) (+ (point) (nth 3 field))))
        (when value (insert " " key " " value))))))

(autoload 'org-museum-rule-inline "org-museum-interactive" nil t)
(autoload 'org-museum-interactive-preview "org-museum-interactive" nil t)

;;;###autoload
(defun org-museum-sql ()
  "Manage the current SQL lesson.  This edits the header only."
  (interactive)
  (let ((block (and (derived-mode-p 'org-mode) (org-museum-sql--at-point))))
    (unless (and block (org-museum-sql--block-p block))
      (user-error "请将光标放在 SQL 或 DuckDB 源块中"))
    (let* ((options (org-museum-sql--read block))
           (off (equal (cdr (assoc ":run" options)) "no"))
           (data (cdr (assoc ":dataset" options)))
           (expected (assoc ":expect-error" options))
           (window (assoc ":window" options))
           (frames (if window "移除窗口对照" "对照上一段 ROWS 窗口"))
           (toggle (if off "启用网页运行" "仅展示，关闭运行"))
           (expect (if expected "取消预期错误" "预期主键冲突"))
           (choice (completing-read
                    (format "SQL · %s · 数据 %s：" (if off "仅展示" "可运行") (or data "自动"))
                    (append (list toggle "预览当前 SQL" "选择样例数据" expect "检查全文")
                            (list "复核当前案例" "批量复核变化")
                            (when (or window (and (not off) (string-match-p "range[ \t\n]+between" (downcase (org-element-property :value block)))))
                              (list frames))) nil t nil nil toggle)))
      (cond
       ((equal choice "批量复核变化") (org-museum-sql-review-changes))
       ((equal choice "复核当前案例") (org-museum-sql-review))
       ((equal choice "预览当前 SQL") (org-museum-interactive-preview))
       ((equal choice "检查全文") (org-museum-sql-check))
       ((equal choice frames)
        (org-museum-sql--set block ":window" (unless window "compare"))
        (message "已更新窗口对照，预览时核对相邻查询"))
       ((equal choice toggle)
        (org-museum-sql--set block ":run" (unless off "no"))
        (message (if off "已启用网页运行" "仅展示，已保留复制和折叠")))
       ((equal choice expect)
        (org-museum-sql--set block ":expect-error" (unless expected "duplicate-key"))
        (message "预期主键冲突%s%s" (if expected "已取消" "已设置") (if off "，当前仍仅展示" "")))
       ((equal choice "选择样例数据")
        (let ((name (completing-read "样例数据：" (cons "自动" (cdr (assoc ":dataset" org-museum-sql--options)))
                                     nil t nil nil (or data "自动"))))
          (org-museum-sql--set block ":dataset" (unless (equal name "自动") name))
          (message "样例数据：%s%s" name (if off "，当前仍仅展示" ""))))))))

(defun org-museum-sql--scan (&optional collect)
  "Return (TOTAL DISABLED ISSUES).  Each issue has line, severity and advice."
  (save-excursion
    (save-restriction
      (widen)
      (let ((total 0) (disabled 0) issues (case-fold-search t))
        (goto-char (point-min))
        (when (re-search-forward "^[ \t]*#\\+begin_src[ \t]+\\(?:sql\\|duckdb\\)\\(?:[ \t]\\|$\\)" nil t)
          (org-element-map (org-element-parse-buffer 'element) 'src-block
            (lambda (block)
              (when (and (org-museum-sql--block-p block)
                         (not (cl-some
                               (lambda (node)
                                 (and (eq (org-element-type node) 'headline)
                                      (or (org-element-property :commentedp node)
                                          (member "noexport" (org-element-property :tags node)))))
                               (org-element-lineage block))))
                (cl-incf total)
                (let ((line (line-number-at-pos (org-element-property :post-affiliated block))))
                  (condition-case err
                      (let ((options (org-museum-sql--read block))
                            (sql (org-element-property :value block)))
                        (when (and collect (not (equal (cdr (assoc ":run" options)) "no")))
                          (funcall collect line (org-museum-sql--bind (org-remove-indentation sql)
                                                                      (cdr (assoc ":bindings" options))) options))
                        (cond
                         ((equal (cdr (assoc ":run" options)) "no") (cl-incf disabled))
                         ((string-match-p "\\`[ \t\r\n]*\\(?:--[^\n]*\n[ \t\r\n]*\\)*\\(?:attach\\|install\\|set\\)[ \t\r\n]+" sql)
                          (push (list line 'warning "本地操作，建议设为仅展示") issues))
                         ((> (length sql) 12000)
                          (push (list line 'warning "超过网页 12000 字符上限，请拆分") issues))))
                    (user-error (push (list line 'error (error-message-string err)) issues))))))))
        (list total disabled (nreverse issues))))))

;;;###autoload
(defun org-museum-sql-check ()
  "Check all SQL headers in the current Org note, jumping to the first problem."
  (interactive)
  (unless (derived-mode-p 'org-mode) (user-error "请在 Org 笔记中检查"))
  (pcase-let* ((`(,total ,disabled ,issues) (org-museum-sql--scan))
               (issue (or (cl-find 'error issues :key #'cadr) (car issues))))
    (if issue
        (progn
          (widen)
          (goto-char (point-min))
          (forward-line (1- (car issue)))
          (org-show-context)
          (message "SQL 第 %d 行：%s（共 %d 项）" (car issue) (nth 2 issue) (length issues)))
      (message "SQL 静态检查通过，%d 块，%d 块仅展示。未执行 SQL" total disabled))
    issues))

(defun org-museum-sql-batch-blocks ()
  "Read JSON-encoded note strings from stdin without visiting files or executing Babel."
  (unless noninteractive (user-error "仅供发布前检查"))
  (let ((coding-system-for-write 'utf-8-unix)
        (notes (json-parse-string (read-string "") :array-type 'list)))
    (princ
     (json-encode
      (vconcat
       (mapcar
        (lambda (text)
          (with-temp-buffer
            (delay-mode-hooks (org-mode))
            (insert text)
            (let (blocks report)
              (setq report
                    (org-museum-sql--scan
                     (lambda (line body options)
                       (push (list (cons 'sourceLine line) (cons 'sql body)
                                   (cons 'dataset (cdr (assoc ":dataset" options)))
                                   (cons 'expectError (cdr (assoc ":expect-error" options)))) blocks))))
              (let ((issue (cl-find 'error (nth 2 report) :key #'cadr)))
                (list (cons 'blocks (vconcat (nreverse blocks)))
                      (cons 'problem (when issue (format "%d %s" (car issue) (nth 2 issue)))))))))
        notes))))))

(provide 'org-museum-sql)
;;; org-museum-sql.el ends here
