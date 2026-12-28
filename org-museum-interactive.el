;;; org-museum-interactive.el --- Explicit inline table experiments -*- lexical-binding: t; -*-
(require 'org)
(require 'org-table)
(require 'subr-x)
(require 'cl-lib)

(defconst org-museum--interactive-keyword
  "^[ \t]*#\\+MUSEUM_INTERACTIVE:[ \t]*\\(average\\|summary\\|rank\\)\\(?:[ \t]+\\(.*\\)\\)?[ \t]*$")

(defun org-museum--interactive-table (kind column)
  "Read the current table. COLUMN is a header, a one-based position or nil."
  (unless (org-at-table-p) (user-error "请在声明下一行放置 Org 表格"))
  (let* ((rows (remove 'hline (org-table-to-lisp)))
         (names (car rows))
         (index (cond ((stringp column) (cl-position column names :test #'equal))
                      ((= (length names) 1) 0)
                      ((and (integerp column) (> column 0)) (1- column))))
         (name (and index (nth index names)))
         (count 0) (sum 0) values)
    (unless (and name (<= 1 (length name) 48)
                 (= (cl-count name names :test #'equal) 1)
                 (not (string-match-p "\\`\\(?:[+-]?[0-9]+\\|NULL\\)\\'" name)))
      (user-error "需要唯一文字表头。多列时请指定列名，例如 average 余额"))
    (unless (<= 3 (length rows) 17)
      (user-error "需要表头和 2–16 行数据"))
    (dolist (row (cdr rows))
      (unless (= (length row) (length names)) (user-error "表格列数不一致"))
      (let ((cell (nth index row)))
        (push (unless (equal (upcase cell) "NULL") (string-to-number cell)) values)
        (unless (equal (upcase cell) "NULL")
          (unless (and (string-match-p "\\`[+-]?[0-9]\\{1,7\\}\\'" cell)
                       (<= (abs (string-to-number cell)) 1000000))
            (user-error "「%s」列只接受 ±1000000 内整数或 NULL" name))
          (cl-incf sum (string-to-number cell))
          (cl-incf count))))
    (cons (if (cdr names) (concat " " name) "")
          (pcase kind
            ("summary"
             (let ((nums (delq nil values)))
               (format "%s：非空行数 %d，合计 %s，最小值 %s，最大值 %s"
                       name count (if nums sum "NULL")
                       (if nums (apply #'min nums) "NULL") (if nums (apply #'max nums) "NULL"))))
            ("rank"
             (setq values (nreverse values))
             (let ((seen nil) (nums (remq nil values)))
               (concat name " 降序（序号/排名/密集排名）："
                       (mapconcat
                        (lambda (x)
                          (if (null x) "—"
                            (let* ((ahead (cl-remove-if-not (lambda (v) (> v x)) nums))
                                   (rank (1+ (length ahead)))
                                   (seq (+ rank (cl-count x seen))))
                              (push x seen)
                              (format "%d/%d/%d" seq rank (1+ (length (delete-dups ahead)))))))
                        values "，"))))
            (_ (if (zerop count) (format "%s：平均值为 NULL（无有效数字）" name)
            (format "%s：%d ÷ %d %s %s，忽略 %d 个 NULL" name sum count
                    (if (zerop (mod (* 100 sum) count)) "=" "≈")
                    (string-remove-suffix ".00" (format "%.2f" (/ (float sum) count)))
                    (- (length (cdr rows)) count))))))))

(defun org-museum--interactive-preview ()
  "Handle C-c C-c only on explicit table declarations."
  (save-excursion
    (beginning-of-line)
    (let ((case-fold-search t))
      (when (looking-at org-museum--interactive-keyword)
        (let ((kind (downcase (match-string-no-properties 1)))
              (column (string-trim (or (match-string-no-properties 2) ""))))
          (unless (org-in-block-p '("src" "example" "export" "comment"))
            (forward-line 1)
            (message "%s" (cdr (org-museum--interactive-table kind
                                (unless (string-empty-p column) column))))))))))

(add-hook 'org-ctrl-c-ctrl-c-hook #'org-museum--interactive-preview)

(defconst org-museum--table-choices
  '(("平均值  average" . "average") ("列统计  summary" . "summary") ("并列排名  rank" . "rank")))

(defun org-museum--choose-table ()
  (cdr (assoc (completing-read "选择实验：" org-museum--table-choices nil t)
              org-museum--table-choices)))

;;;###autoload
(defun org-museum-average ()
  "切换当前表格列的平均值实验。"
  (interactive)
  (org-museum-interactive "average"))

;;;###autoload
(defun org-museum-interactive (&optional kind)
  "为当前表格添加实验，已有声明时移除。空行插入例表，声明行按 C-c C-c 复算。"
  (interactive)
  (unless (derived-mode-p 'org-mode) (user-error "请在 Org 笔记中操作"))
  (when (org-in-block-p '("src" "example" "export" "comment"))
    (user-error "请在代码块外操作"))
  (when (and kind (not (rassoc kind org-museum--table-choices))) (user-error "未知实验"))
  (let ((case-fold-search t))
    (atomic-change-group
      (cond
       ((save-excursion (beginning-of-line) (looking-at org-museum--interactive-keyword))
        (when (and kind (not (equal kind (downcase (match-string-no-properties 1)))))
          (user-error "此表已绑定其他实验，请先移除"))
        (delete-region (line-beginning-position) (line-beginning-position 2))
        (message "已移除实验，表格已保留"))
       ((org-at-table-p)
        (let ((top (org-table-begin))
              (col (org-table-current-column)))
          (save-excursion
            (goto-char top)
            (if (and (zerop (forward-line -1)) (looking-at org-museum--interactive-keyword))
                (progn
                  (when (and kind (not (equal kind (downcase (match-string-no-properties 1)))))
                    (user-error "此表已绑定其他实验，请先移除"))
                  (delete-region (point) top) (message "已移除实验，表格已保留"))
              (when (looking-at "^[ \t]*#\\+MUSEUM_INTERACTIVE:")
                (user-error "表格已有其他实验声明"))
              (goto-char top)
              (let* ((op (or kind (org-museum--choose-table)))
                     (result (org-museum--interactive-table op col)))
                (insert "#+MUSEUM_INTERACTIVE: " op (car result) "\n")
                (message "%s" (cdr result)))))))
       ((save-excursion (beginning-of-line) (looking-at "[ \t]*$"))
        (beginning-of-line)
        (let ((op (or kind (org-museum--choose-table))))
          (insert "#+MUSEUM_INTERACTIVE: " op "\n"
                  (if (equal op "rank")
                      "| 成绩 |\n|------|\n|   90 |\n|   90 |\n|   80 |\n"
                    "| 数值 |\n|------|\n|  100 |\n|  200 |\n| NULL |\n")))
        (forward-line -3)
        (skip-chars-forward "| ")
        (message "直接修改数字，在声明行按 C-c C-c 复算"))
       (t (user-error "请将光标放在数值列、声明行或空行"))))))

(provide 'org-museum-interactive)
;;; org-museum-interactive.el ends here
