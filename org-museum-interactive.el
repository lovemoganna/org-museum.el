;;; org-museum-interactive.el --- Explicit inline table experiments -*- lexical-binding: t; -*-
(require 'org)
(require 'org-table)
(require 'subr-x)
(require 'cl-lib)

(defconst org-museum--interactive-keyword
  "^[ \t]*#\\+MUSEUM_INTERACTIVE:[ \t]*\\(average\\|summary\\|rank\\|group\\|join\\|condition\\)\\(?:[ \t]+\\(.*\\)\\)?[ \t]*$")

(defun org-museum--integer (cell name)
  (unless (and (string-match-p "\\`[+-]?[0-9]\\{1,7\\}\\'" cell)
               (<= (abs (string-to-number cell)) 1000000))
    (user-error "「%s」需要 ±1000000 内的整数" name))
  (string-to-number cell))

(defun org-museum--literal-rows ()
  "Keep negative values starting immediately after a pipe, unlike Org separators."
  (save-excursion
    (goto-char (org-table-begin))
    (let ((end (org-table-end)) rows)
      (while (< (point) end)
        (let ((line (string-trim (buffer-substring-no-properties
                                  (line-beginning-position) (line-end-position)))))
          (unless (string-match-p "\\`|[-+]+|\\'" line)
            (unless (and (string-prefix-p "|" line) (string-suffix-p "|" line)
                         (> (length line) 1))
              (user-error "表格每行需要以 | 结尾"))
            (push (mapcar #'string-trim (split-string (substring line 1 -1) "|" nil)) rows)))
        (forward-line))
      (nreverse rows))))

(defun org-museum--pair-rows (labels)
  "Read a two-column group table or one side of a join.  LABELS means right side."
  (let* ((rows (org-museum--literal-rows))
         (fields (car rows)))
    (unless (and (= 2 (length fields)) (<= 2 (length rows) 17)
                 (not (equal (car fields) (cadr fields)))
                 (cl-every (lambda (f)
                             (and (<= 1 (length f) 48)
                                  (not (string-match-p "[<>[:cntrl:]]\\|[ ][ ]" f)))) fields))
      (user-error "需要两个不同的表头以及 1–16 行数据"))
    (cl-loop for row in (cdr rows)
             for key = (car row) for value = (cadr row)
             do (unless (= (length row) 2) (user-error "每行需要两列"))
             do (dolist (text (if labels row (list key)))
                  (unless (and (<= 1 (length text) 32) (not (string-match-p "[<>[:cntrl:]]\\|[ ][ ]" text)))
                    (user-error "键和标签需要 1–32 个普通字符")))
             collect (cons (unless (equal (upcase key) "NULL") key)
                           (cond (labels value)
                                 ((equal (upcase value) "NULL") nil)
                                 (t (org-museum--integer value (cadr fields))))))))

(defun org-museum--group-preview (rows)
  (mapconcat
   (lambda (key)
     (let* ((group (cl-remove-if-not (lambda (r) (equal key (car r))) rows))
            (nums (delq nil (mapcar #'cdr group)))
            (total (apply #'+ nums)))
       (format "%s：%d 行，非空 %d，合计 %s，均值 %s"
               (or key "NULL") (length group) (length nums) (if nums total "NULL")
               (if nums (format "%.2f" (/ (float total) (length nums))) "NULL"))))
   (delete-dups (mapcar #'car rows)) "；"))

(defun org-museum--join-preview (rows)
  "Read the right table, then compute the LEFT JOIN without running source code."
  (save-excursion
    (goto-char (org-table-end))
    (unless (looking-at "[ \t]*$") (user-error "请用空行分隔左右两表"))
    (skip-chars-forward " \t\n")
    (unless (and (not (eobp)) (org-at-table-p)) (user-error "请在左表下空一行，放置两列右表"))
    (let ((right (org-museum--pair-rows t))
          (count 0) (missing 0) (extra 0) sum)
      (pcase-dolist (`(,key . ,value) rows)
        (let ((n (if key (cl-count key right :key #'car :test #'equal) 0)))
          (cl-incf count (max n 1))
          (when (zerop n) (cl-incf missing))
          (cl-incf extra (max 0 (1- n)))
          (when value (setq sum (+ (or sum 0) (* value (max n 1)))))))
      (format "LEFT JOIN：%d 行，未匹配 %d 行，额外匹配 %d 行，合计 %s"
              count missing extra (or sum "NULL")))))

(defun org-museum--interactive-table (kind column)
  (unless (org-at-table-p) (user-error "请在声明下一行放置 Org 表格"))
  (pcase kind
    ((or "group" "join")
     (when (stringp column) (user-error "%s 使用两列表格，不需要列名" kind))
     (let ((rows (org-museum--pair-rows nil)))
       (cons "" (if (equal kind "group") (org-museum--group-preview rows)
                  (org-museum--join-preview rows)))))
    ("condition"
     (if (integerp column)
         (org-museum--numeric-table kind column 60)
       (unless (and column (string-match "\\`\\([^ \t]+\\)\\(?:[ \t]+\\(.+\\)\\)?\\'" column))
         (user-error "请填写阈值，如 condition 60 成绩"))
       (let ((number (match-string 1 column))
             (field (match-string 2 column)))
         (org-museum--numeric-table kind field (org-museum--integer number "阈值")))))
    (_ (org-museum--numeric-table kind column))))

(defun org-museum--numeric-table (kind column &optional threshold)
  "Read the current table. COLUMN is a header, a one-based position or nil."
  (unless (org-at-table-p) (user-error "请在声明下一行放置 Org 表格"))
  (let* ((rows (org-museum--literal-rows))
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
    (unless (<= (if threshold 2 3) (length rows) 17)
      (user-error "需要表头和 %d–16 行数据" (if threshold 1 2)))
    (dolist (row (cdr rows))
      (unless (= (length row) (length names)) (user-error "表格列数不一致"))
      (let* ((cell (nth index row))
             (value (unless (equal (upcase cell) "NULL") (org-museum--integer cell name))))
        (push value values)
        (when value
          (cl-incf sum value)
          (cl-incf count))))
    (cons (concat (when threshold (format " %d" threshold))
                  (when (cdr names) (concat " " name)))
          (pcase kind
            ("condition"
             (format "%s >= %d：%s" name threshold
                     (mapconcat (lambda (v) (cond ((null v) "未知") ((>= v threshold) "真") (t "假")))
                                (nreverse values) "，")))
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
  '(("平均值  average" . "average") ("列统计  summary" . "summary") ("并列排名  rank" . "rank")
    ("分组统计  group" . "group") ("关联两表  join" . "join") ("条件判断  condition" . "condition")))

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
        (let ((op (or kind (org-museum--choose-table))) (start (point)))
          (insert "#+MUSEUM_INTERACTIVE: " op (if (equal op "condition") " 60\n" "\n")
                  (pcase op
                    ("group" "| 币种 | 金额 |\n|------+------|\n| CNY  |  100 |\n| CNY  |  200 |\n| USD  |   50 |\n")
                    ("join" "| 键   | 金额 |\n|------+------|\n| A    |   80 |\n| B    |   40 |\n| NULL |   20 |\n\n| 键   | 标签 |\n|------+------|\n| A    | 甲   |\n| A    | 乙   |\n| NULL | 丙   |\n")
                    ("condition" "| 成绩 |\n|------|\n|   59 |\n|   60 |\n| NULL |\n")
                    ("rank" "| 成绩 |\n|------|\n|   90 |\n|   90 |\n|   80 |\n")
                    (_ "| 数值 |\n|------|\n|  100 |\n|  200 |\n| NULL |\n")))
          (goto-char start)
          (forward-line 3))
        (skip-chars-forward "| ")
        (message "直接修改数字，在声明行按 C-c C-c 复算"))
       (t (user-error "请将光标放在数值列、声明行或空行"))))))

(provide 'org-museum-interactive)
;;; org-museum-interactive.el ends here
