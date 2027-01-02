;;; org-museum-interactive.el --- Explicit inline table experiments -*- lexical-binding: t; -*-
(require 'org)
(require 'org-table)
(require 'org-id)
(require 'json)
(require 'org-museum-sql)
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
             for n from 1 for key = (car row) for value = (cadr row)
             do (unless (= (length row) 2) (user-error "数据第 %d 行需要两列" n))
             do (dolist (text (if labels row (list key)))
                  (unless (and (<= 1 (length text) 32) (not (string-match-p "[<>[:cntrl:]]\\|[ ][ ]" text)))
                    (user-error "数据第 %d 行「%s」需要 1–32 个普通字符"
                                n (if (eq text key) (car fields) (cadr fields)))))
             collect (cons (unless (equal (upcase key) "NULL") key)
                           (cond (labels value)
                                 ((equal (upcase value) "NULL") nil)
                                 (t (org-museum--integer value (format "数据第 %d 行，第 2 列 %s" n (cadr fields)))))))))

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
    (cl-loop for row in (cdr rows) for n from 1 do
      (unless (= (length row) (length names)) (user-error "数据第 %d 行应有 %d 列" n (length names)))
      (let* ((cell (nth index row))
             (value (unless (equal (upcase cell) "NULL")
                      (org-museum--integer cell (format "数据第 %d 行，第 %d 列 %s" n (1+ index) name)))))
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
  (or (cdr (assoc (completing-read "选择实验：" org-museum--table-choices nil t)
                  org-museum--table-choices))
      (user-error "未选择实验")))

(defun org-museum--completion-fields ()
  "Return unique text headers from the following table, without reading data."
  (save-excursion
    (when (and (zerop (forward-line)) (looking-at "[ \t]*|\\(.*\\)|[ \t]*$"))
      (let ((names (mapcar #'string-trim (split-string (match-string 1) "|" nil))))
        (when (cdr names)
          (cl-remove-if-not
           (lambda (name)
             (and (<= 1 (length name) 48)
                  (= 1 (cl-count name names :test #'equal))
                  (not (string-match-p "^[+-]?[0-9]+$\\|^NULL$" name))))
           names))))))

(defun org-museum--argument-context (end)
  "Read the operation and its arguments from the current directive match."
  (let* ((op (downcase (match-string 1)))
         (start (match-beginning 1))
         (args (match-string 2))
         (pos (match-beginning 2))
         (label (car (rassoc op org-museum--table-choices)))
         (threshold-end
          (and (equal op "condition")
               (string-match (rx string-start (opt (any "+-")) (+ digit)
                                 (or (+ blank) string-end)) args)
               (match-end 0))))
    (cond
     ((not label)
      (when (= end (+ start (length op)))
        (list 'operation start (mapcar #'cdr org-museum--table-choices) "选择实验类型")))
     ((equal op "group") (list 'done end nil "两列：分组键、数值"))
     ((equal op "join") (list 'done end nil "左表为键、数值，空一行后放右表：键、标签"))
     ((and (equal op "condition") (not threshold-end))
      (list 'threshold pos nil "输入整数阈值，默认 60。多列时在阈值后指定列名"))
     (t
      (let ((fields (org-museum--completion-fields)))
        (list 'field (+ pos (or threshold-end 0)) fields
              (concat label " · " (if fields (mapconcat #'identity fields " / ")
                                     "单列可省略列名，多列请指定列名"))))))))

(defun org-museum--completion-context ()
  "Return (TYPE START CANDIDATES HINT) at the end of a Museum directive."
  (when (and (eolp) (not (bobp)))
    (save-match-data
      (save-excursion
        (let ((end (point)) (case-fold-search t) (keyword "#+MUSEUM_INTERACTIVE:"))
          (beginning-of-line)
          (when (and (looking-at "[ \t]*#\\+mu")
                     (not (org-in-block-p '("src" "example" "export" "comment"))))
            (back-to-indentation)
            (cond
             ((string-prefix-p (buffer-substring-no-properties (point) end) keyword t)
              (list 'keyword (point) (list (concat keyword " ")) "选择实验类型"))
             ((looking-at "#\\+MUSEUM_INTERACTIVE:[ \t]*\\([^ \t\n]*\\)[ \t]*\\(.*\\)$")
              (org-museum--argument-context end)))))))))


(defun org-museum--experiment-annotation (op)
  (when-let* ((label (car (rassoc op org-museum--table-choices))))
    (concat "  " (car (split-string label)))))

(defun org-museum--experiment-capf ()
  (pcase-let ((`(,type ,start ,choices ,_) (org-museum--completion-context)))
    (when (and choices (or (not (eq type 'field)) (< start (point))
                           (memq (char-before) '(32 9))))
      (append (list start (point) choices :exclusive 'no)
              (when (eq type 'operation)
                (list :annotation-function #'org-museum--experiment-annotation))))))

(defun org-museum--experiment-hint ()
  (when (memq last-command-event '(32 ?:))
    (when-let* ((context (org-museum--completion-context)))
      (message "%s%s" (nth 3 context) (if (or (nth 2 context) (eq (car context) 'threshold)) " · TAB 补全" "")))))

(defun org-museum--experiment-tab ()
  (when-let* ((context (org-museum--completion-context)))
    (pcase-let* ((`(,type ,start ,choices ,hint) context)
                 (prefix (buffer-substring-no-properties start (point)))
                 (matches (cl-remove-if-not (lambda (s) (string-prefix-p prefix s (not (eq type 'field))))
                                            choices))
                 (value
                  (cond
                   ((eq type 'threshold)
                    (number-to-string
                     (org-museum--integer (read-string "阈值：" prefix nil "60") "阈值")))
                   ((null matches) nil)
                   ((null (cdr matches)) (car matches))
                   ((eq type 'operation)
                    (cdr (assoc (completing-read "选择实验：" (cl-remove-if-not
                               (lambda (pair) (member (cdr pair) matches)) org-museum--table-choices)
                                                nil t) org-museum--table-choices)))
                   (t (completing-read "计算列：" matches nil t)))))
      (when (and value (not (string-empty-p value)) (not (equal value prefix)))
        (atomic-change-group
          (delete-region start (point))
          (when (and (memq type '(field threshold)) (not (memq (char-before) '(32 9))))
            (insert " "))
          (insert value)
          (when (and (eq type 'operation)
                     (or (equal value "condition")
                         (and (not (member value '("group" "join")))
                              (org-museum--completion-fields))))
            (insert " "))))
      (message "%s" (if (and choices (not matches))
                         (concat "没有匹配项 · " hint)
                       (or (nth 3 (org-museum--completion-context)) hint)))
      t)))

(defun org-museum--enable-table-completion ()
  (add-hook 'completion-at-point-functions #'org-museum--experiment-capf -90 t)
  (add-hook 'org-cycle-tab-first-hook #'org-museum--experiment-tab -90 t)
  (add-hook 'post-self-insert-hook #'org-museum--experiment-hint nil t))

(add-hook 'org-mode-hook #'org-museum--enable-table-completion 90)

(defun org-museum--table-marker ()
  "Find the declaration from either side of a join."
  (save-excursion
    (beginning-of-line)
    (cond
     ((looking-at org-museum--interactive-keyword) (point))
     ((org-at-table-p)
      (goto-char (org-table-begin))
      (when (zerop (forward-line -1))
        (cond
         ((looking-at org-museum--interactive-keyword) (point))
         ((looking-at "[ \t]*$")
          (skip-chars-backward " \t\n")
          (when (org-at-table-p)
            (goto-char (org-table-begin))
            (when (and (zerop (forward-line -1))
                       (looking-at org-museum--interactive-keyword)
                       (equal (downcase (match-string 1)) "join"))
              (point))))))))))

(defconst org-museum--preview-script
  (expand-file-name "tools/preview_table.py"
                    (file-name-directory (or load-file-name buffer-file-name))))
(defvar org-museum--preview-process nil)

(defun org-museum--serve-table (text)
  (org-museum--serve-preview text nil))

(defun org-museum--serve-preview (text mode)
  (with-temp-buffer
    (let* ((proc (make-process
                  :name "museum-preview" :buffer (current-buffer) :noquery t
                  :connection-type 'pipe :coding 'utf-8-unix :sentinel #'ignore
                  :command (append (list (or (bound-and-true-p org-museum-source-sync-python) "python")
                                         "-X" "utf8" org-museum--preview-script)
                                   (cond ((eq mode 'lab) '("--lab"))
                                         (mode '("--sql"))))))
           (deadline (+ 5 (float-time))) url)
      (unwind-protect
          (progn
            (process-send-string proc text)
            (process-send-eof proc)
            (while (and (process-live-p proc) (< (float-time) deadline)
                        (not (string-search "\n" (buffer-string))))
              (accept-process-output proc 0.1))
            (setq url (string-trim (buffer-string)))
            (unless (and (process-live-p proc)
                         (string-match-p (rx string-start "http://127.0.0.1:" (+ digit) "/"
                                             (+ (any alnum "-_")) string-end) url))
              (user-error "预览失败：%s" (if (string-empty-p url) "检查 Python 或启动超时" url)))
            (set-process-buffer proc nil)
            (when (process-live-p org-museum--preview-process)
              (delete-process org-museum--preview-process))
            (setq org-museum--preview-process proc)
            url)
        (unless (eq proc org-museum--preview-process) (delete-process proc))))))

(defun org-museum--preview-lab ()
  "Preview the single declaration in this section without sending its prose."
  (save-excursion
    (when (org-before-first-heading-p) (user-error "请将实验声明放在带 CUSTOM_ID 的标题下"))
    (org-back-to-heading t)
    (let ((id (org-entry-get nil "CUSTOM_ID" nil))
          (limit (save-excursion (outline-next-heading) (point)))
          (case-fold-search t) value)
      (while (re-search-forward "^[ \t]*#\\+MUSEUM_LAB:" limit t)
        (let ((element (org-element-at-point)))
          (when (and (org-museum--lab-keyword-p element)
                     (equal (org-element-property :key element) "MUSEUM_LAB"))
            (when value (user-error "本节包含多个实验，请按标题拆分"))
            (setq value (org-element-property :value element)))))
      (unless value (user-error "请将光标放在 SQL、交互表格或包含 MUSEUM_LAB 的章节中"))
      (unless id (user-error "当前标题缺少 CUSTOM_ID"))
      (org-back-to-heading t)
      (forward-line 1)
      (unless (looking-at-p "^[ 	]*:PROPERTIES:[ 	]*$")
        (user-error "发布器要求 :PROPERTIES: 紧跟本节标题"))
      (browse-url
       (org-museum--serve-preview
        (json-encode (list (cons 'anchor id) (cons 'value value))) 'lab)))))

;;;###autoload
(defun org-museum-interactive-preview ()
  "预览光标处的 SQL、交互表格或当前章节实验，包括尚未保存的修改。"
  (interactive)
  (unless (derived-mode-p 'org-mode) (user-error "请在 Org 笔记中操作"))
  (let ((block (org-museum-sql--at-point)))
    (cond
     (block (org-museum--preview-sql block))
     ((org-in-block-p '("src" "example" "export" "comment"))
      (user-error "请在 Org 正文中操作"))
     ((org-museum--table-marker) (org-museum--preview-current-table))
     (t (org-museum--preview-lab)))))

(defun org-museum--previous-window-query (block)
  "Read the preceding visible SQL source only, never resolve Babel references."
  (save-excursion
    (goto-char (org-element-property :post-affiliated block))
    (unless (re-search-backward "^[ \t]*#\\+begin_src[ \t]+\\(?:sql\\|duckdb\\)\\b" nil t)
      (user-error "未找到上一段 SQL"))
    (let* ((previous (org-museum-sql--at-point))
           (opts (and previous (org-museum-sql--read previous))))
      (unless (and previous (not (equal (cdr (assoc ":run" opts)) "no"))
                   (member (cdr (assoc ":dataset" opts)) '(nil "employees"))
                   (not (assoc ":expect-error" opts))
                   (not (cl-some (lambda (node)
                                   (or (org-element-property :commentedp node)
                                       (member "noexport" (org-element-property :tags node))))
                                 (org-element-lineage previous))))
        (user-error "上一段 SQL 需为可运行的公开员工样例"))
      (org-remove-indentation (org-element-property :value previous)))))

(defun org-museum--preview-sql (block)
  (let* ((options (org-museum-sql--read block))
         (body (org-element-property :value block))
         (case-fold-search t)
         (payload (json-encode
                   (list (cons 'sql (org-remove-indentation body))
                         (cons 'previous (when (and (assoc ":window" options)
                                                    (not (equal (cdr (assoc ":run" options)) "no")))
                                           (org-museum--previous-window-query block)))
                         (cons 'vars (cdr (assoc ":vars" options)))
                         (cons 'language (downcase (org-element-property :language block)))
                         (cons 'run (cdr (assoc ":run" options)))
                         (cons 'dataset (cdr (assoc ":dataset" options)))
                         (cons 'expected (cdr (assoc ":expect-error" options)))))))
    (when (string-match-p "^[ \t]*#\\+begin_src\\(?:[ \t]\\|$\\)" body)
      (user-error "检测到嵌套代码块，请先补齐 #+end_src"))
    (browse-url (org-museum--serve-preview payload t))))

(defun org-museum--preview-current-table ()
  (unless (and (derived-mode-p 'org-mode)
               (not (org-in-block-p '("src" "example" "export" "comment"))))
    (user-error "请在 Org 正文中操作"))
  (save-excursion
    (let* ((case-fold-search t)
           (start (or (org-museum--table-marker) (user-error "请将光标放在实验声明或表格中"))))
      (goto-char start)
      (org-museum--interactive-preview)
      (let ((join (looking-at "[ \t]*#\\+MUSEUM_INTERACTIVE:[ \t]+join")))
        (forward-line)
        (goto-char (org-table-end))
        (when join
          (skip-chars-forward " \t\n")
          (goto-char (org-table-end)))
        (browse-url (org-museum--serve-table (buffer-substring-no-properties start (point))))))))

(defun org-museum--edit-table (kind old)
  "Validate before replacing only the declaration."
  (let ((result
         (save-excursion
           (forward-line)
           (unless (org-at-table-p) (user-error "声明下一行需要表格"))
           (if (member kind '("group" "join"))
               (org-museum--interactive-table kind nil)
             (let* ((names (car (org-museum--literal-rows)))
                    (field (and (cdr names)
                                (completing-read "计算列：" names nil t nil nil
                                                 (car (member (cdr old) names)))))
                    (limit (when (equal kind "condition")
                             (org-museum--integer
                              (read-string "阈值：" nil nil (or (car old) "60")) "阈值"))))
               (org-museum--numeric-table kind field limit))))))
    (back-to-indentation)
    (atomic-change-group
      (delete-region (point) (line-end-position))
      (insert "#+MUSEUM_INTERACTIVE: " kind (car result)))
    (message "%s" (cdr result))))

(defun org-museum--manage-table (start)
  (save-excursion
    (goto-char start)
    (looking-at org-museum--interactive-keyword)
    (let* ((kind (downcase (match-string 1)))
           (args (string-trim (or (match-string 2) "")))
           (old (if (and (equal kind "condition")
                         (string-match "^\\([^ \t]+\\)[ \t]*" args))
                    (cons (match-string 1 args) (substring args (match-end 0)))
                  (cons nil args)))
           (params (or (equal kind "condition")
                       (and (not (member kind '("group" "join")))
                            (save-excursion (forward-line)
                                            (and (org-at-table-p)
                                                 (search-forward "|" (line-end-position) t 3))))))
           (items (append '("预览当前实验" "切换组件") (when params '("修改参数"))
                          '("立即复算" "移除实验"))))
      (pcase (completing-read "当前实验：" items nil t nil nil (car items))
        ("预览当前实验" (org-museum-interactive-preview))
        ("立即复算" (org-museum--interactive-preview))
        ("移除实验" (org-museum-interactive kind))
        ("切换组件" (org-museum--edit-table (org-museum--choose-table) old))
        ("修改参数" (org-museum--edit-table kind old))))))

;;;###autoload
(defun org-museum-average ()
  "切换当前表格列的平均值实验。"
  (interactive)
  (org-museum-interactive "average"))

(defconst org-museum--lab-choices
  '(("加权均值与阈值" . "variable") ("共享设备" . "shared")
    ("余额核对" . "balance") ("对象关系" . "relation")
    ("过程推演" . "process") ("决策与反例" . "decision")
    ("均值与空值" . "average") ("窗口排名 · sql-win-009" . "rank")
    ("连接对比 · sql-join-002" . "join") ("同币种均值 · m03" . "mean")))

(defconst org-museum--lab-metrics
  '(("variable" terms "个样本") ("shared" links "条关联") ("balance" entries "笔流水")
    ("relation" nodes "个实体") ("process" steps "个步骤") ("decision" options "个选项")
    ("average" values "个数值") ("rank" cases "个场景") ("join" cases "个场景")
    ("mean" cases "个场景")))

(defun org-museum--lab-summary (value)
  "Summarize known JSON locally. Never evaluate or display user-supplied labels."
  (when (<= (length value) 16384)
    (ignore-errors
      (let* ((lab (json-parse-string value :object-type 'alist))
             (kind (alist-get 'kind lab))
             (metric (assoc kind org-museum--lab-metrics))
             (rows (alist-get (cadr metric) (if (eq (cadr metric) 'cases) lab (alist-get 'data lab))))
             (title (car (rassoc kind org-museum--lab-choices))))
        (when (and metric title (vectorp rows))
          (format "▶ %s · %d %s" (car (split-string title " · ")) (length rows) (nth 2 metric)))))))

(defun org-museum--drop-lab-overlay (overlay &rest _)
  (delete-overlay overlay))

(defun org-museum--lab-overlay (tag)
  (cl-find-if (lambda (o) (overlay-get o tag)) (overlays-at (line-beginning-position))))

(defun org-museum--line-overlay (tag)
  (let ((o (make-overlay (line-beginning-position) (line-end-position))))
    (overlay-put o tag t)
    (overlay-put o 'evaporate t)
    (dolist (hook '(modification-hooks insert-in-front-hooks insert-behind-hooks))
      (overlay-put o hook '(org-museum--drop-lab-overlay)))
    o))

(defun org-museum--lab-keyword-p (element)
  (and (eq (org-element-type element) 'keyword)
       (not (org-element-lineage element '(quote-block center-block special-block
                                          comment-block example-block src-block export-block)))))

(defun org-museum--protect-folded-lab ()
  "Reveal the source before a keystroke can edit hidden characters."
  (when (and (not (use-region-p))
             (memq this-command '(org-delete-backward-char org-delete-char delete-char
                                  delete-forward-char backward-delete-char-untabify
                                  delete-backward-char backward-kill-word kill-word
                                  org-self-insert-command self-insert-command yank org-yank)))
    (when-let* ((o (org-museum--lab-overlay 'museum-fold)))
      (delete-overlay o)
      (setq this-command #'ignore)
      (message "已展开实验，原文未修改。TAB 可重新折叠"))))

(defun org-museum--fold-lab-line ()
  (save-excursion
    (beginning-of-line)
    (let ((case-fold-search t))
      (when (and (looking-at-p "^[ \t]*#\\+MUSEUM_LAB:")
                 (not (org-museum--lab-overlay 'museum-fold)))
        (let ((element (org-element-at-point)))
          (when (org-museum--lab-keyword-p element)
            (when-let* ((label (org-museum--lab-summary (org-element-property :value element))))
              (let ((o (org-museum--line-overlay 'museum-fold)))
                (add-hook 'pre-command-hook #'org-museum--protect-folded-lab nil t)
                (overlay-put o 'display (propertize label 'face 'org-meta-line))
                (overlay-put o 'help-echo "TAB 展开声明 · M-x org-museum-interactive 管理实验")
                t))))))))

(defun org-museum--toggle-lab-line ()
  (when (and (not (region-active-p)) (not (org-at-heading-p)))
    (if-let* ((o (org-museum--lab-overlay 'museum-fold)))
        (progn (delete-overlay o) t)
      (org-museum--fold-lab-line))))

(defvar-local org-museum--saved-experiments nil)

(defun org-museum--lab-section-id ()
  "Match the publisher's immediate property drawer placement."
  (save-excursion
    (unless (org-before-first-heading-p)
      (org-back-to-heading t)
      (when (save-excursion (forward-line) (looking-at-p "^[ \t]*:PROPERTIES:[ \t]*$"))
        (org-entry-get nil "CUSTOM_ID")))))

(defun org-museum--table-snippet ()
  "Capture the literal table, including the second side of a JOIN."
  (save-excursion
    (let ((start (point))
          (join (looking-at-p "^[ \t]*#\\+MUSEUM_INTERACTIVE:[ \t]+join\\b")))
      (forward-line)
      (while (looking-at-p "^[ \t]*|") (forward-line))
      (when join
        (while (and (not (eobp)) (looking-at-p "^[ \t]*$")) (forward-line))
        (while (looking-at-p "^[ \t]*|") (forward-line)))
      (buffer-substring-no-properties start (point)))))

(defun org-museum--experiments (&optional fold)
  "Return positions and literal inputs. Ignore prose, examples and source blocks."
  (let ((case-fold-search t) (counts (make-hash-table :test 'equal)) items)
    (goto-char (point-min))
    (while (re-search-forward "^[ \t]*#\\+MUSEUM_\\(LAB\\|INTERACTIVE\\):" nil t)
      (let ((lab (equal (upcase (match-string 1)) "LAB")))
        (save-excursion
          (beginning-of-line)
          (when (org-museum--lab-keyword-p (org-element-at-point))
            (when (and fold lab) (org-museum--fold-lab-line))
            (push (cons (point)
                        (if lab
                            (let ((id (or (org-museum--lab-section-id) "")))
                              (cl-incf (gethash id counts 0))
                              (list (cons 'anchor id)
                                    (cons 'value (org-element-property :value (org-element-at-point)))))
                          (list (cons 'table (org-museum--table-snippet)))))
                  items)))))
    (dolist (item items)
      (when-let* ((id (alist-get 'anchor (cdr item))))
        (when (> (gethash id counts) 1)
          (push (cons 'duplicate t) (cdr item)))))
    (nreverse items)))

(defvar-local org-museum--pending-lab-check nil)

(defconst org-museum--model-index-id "9c6e12b4-5a87-4d03-bf21-76a8e0c439d2")

(defun org-museum--model-buffer-p ()
  (or (and buffer-file-name
           (equal (file-name-base buffer-file-name) org-museum--model-index-id))
      (save-excursion
        (goto-char (point-min))
        (let ((case-fold-search t))
          (re-search-forward
           (concat "^#\\+WIKI_ID:[ \t]*" org-museum--model-index-id "[ \t]*$")
           (save-excursion (or (re-search-forward "^\\* " nil t) (point-max))) t)))))

(defun org-museum--show-model-issues (issues)
  (remove-overlays (point-min) (point-max) 'museum-model-warning t)
  (dolist (issue (append issues nil))
    (goto-char (point-min))
    (forward-line (1- (alist-get 'line issue)))
    (let ((o (org-museum--line-overlay 'museum-model-warning)))
      (when (looking-at-p "- 状态：已验证")
        (overlay-put o 'display (propertize "- 状态：" 'face 'warning)))
      (overlay-put o 'after-string
                   (propertize (concat "  ⚠ " (alist-get 'message issue)
                                       (if (eq t (alist-get 'sql issue))
                                           " · M-x org-museum-sql-review"
                                         " · M-x org-museum-model-review")) 'face 'warning))
      (overlay-put o 'help-echo "原文和核验记录不一致，保存不会修改原文。"))))

(defun org-museum--apply-model-stamps (rows)
  "Update only the reviewed drawer lines. Never save or publish."
  (save-excursion
    (save-restriction
      (widen)
      (atomic-change-group
        (dolist (row (sort (append rows nil)
                           (lambda (a b) (> (alist-get 'slot a) (alist-get 'slot b)))))
          (goto-char (point-min))
          (forward-line (alist-get 'slot row))
          (let ((old (alist-get 'old row)) (stamp (alist-get 'stamp row)))
            (unless (and (string-match-p "\\`:MUSEUM_REVIEW: v1-[0-9a-f]\\{64\\}\\'" stamp)
                         (equal (or old ":END:") (buffer-substring-no-properties
                                                 (point) (line-end-position))))
              (user-error "核验记录与当前正文不匹配"))
            (when old (delete-region (point) (line-beginning-position 2)))
            (insert stamp "\n"))))
      (org-museum--show-model-issues []))))

(defvar-local org-museum--model-review-process nil)

;;;###autoload
(defun org-museum-model-review ()
  "核对当前模型库与已提交的其他笔记。通过后只更新缓冲区内的核验记录。"
  (interactive)
  (save-restriction
    (widen)
    (unless (and buffer-file-name (not (file-remote-p buffer-file-name))
                 (org-museum--model-buffer-p))
      (user-error "请在本地局部本体模型库中运行"))
    (when (and org-museum--model-review-process (process-live-p org-museum--model-review-process))
      (user-error "本篇正在复核"))
    (let* ((root (or (locate-dominating-file buffer-file-name "museum.json")
                     (user-error "未找到笔记仓库 museum.json")))
           (script (expand-file-name "../test/model_review.py"
                                     (file-name-directory org-museum--preview-script)))
           (source (current-buffer))
           (tick (buffer-chars-modified-tick))
           (text (buffer-substring-no-properties (point-min) (point-max))))
      (when (yes-or-no-p "已确认业务口径与预期？运行全套测试，通过后仅更新当前缓冲区的核验记录 ")
        (let* ((log (generate-new-buffer "*Museum 模型复核*"))
               (proc
                (make-process
                 :name "museum-model-review" :buffer log :noquery t
                 :coding 'utf-8-unix :connection-type 'pipe
                 :command (list (or (bound-and-true-p org-museum-source-sync-python) "python")
                                "-X" "utf8" "-u" script (expand-file-name (directory-file-name root))
                                (expand-file-name invocation-name invocation-directory))
                 :sentinel
                 (lambda (process _)
                   (when (and (memq (process-status process) '(exit signal))
                              (buffer-live-p source))
                     (with-current-buffer source
                       (cond
                        ((not (and (zerop (process-exit-status process)) (buffer-live-p log)))
                         (message "复核未完成，原文未改。请查看 %s" (buffer-name log)))
                        ((/= tick (buffer-chars-modified-tick))
                         (message "复核期间正文有变化，已丢弃旧结果"))
                        (t
                         (let ((rows (with-current-buffer log
                                       (goto-char (point-max))
                                       (when (re-search-backward "^MUSEUM-REVIEW \\(.+\\)$" nil t)
                                         (json-parse-string (match-string 1)
                                                            :object-type 'alist :null-object nil)))))
                           (unless (vectorp rows) (user-error "核验回执无效"))
                           (org-museum--apply-model-stamps rows)
                           (message "复核通过，更新 %d 条记录，未自动保存或发布" (length rows)))))))))))
          (setq org-museum--model-review-process proc)
          (process-send-string proc text)
          (process-send-eof proc)
          (message "后台复核中，可查看 %s" (buffer-name log)))))))

(defun org-museum--show-lab-issues (changed issues)
  (let (first)
    (cl-mapc
     (lambda (item issue)
       (if (and (assq 'review (cdr item)) (vectorp issue))
           (progn
             (org-museum--show-model-issues issue)
             (when (> (length issue) 0)
               (setq first (alist-get 'message (aref issue 0)))))
         (goto-char (car item))
         (when-let* ((o (org-museum--lab-overlay 'museum-warning))) (delete-overlay o))
         (if issue
             (let ((o (org-museum--line-overlay 'museum-warning)))
               (overlay-put o 'after-string (propertize (concat "  ⚠ " issue) 'face 'warning))
               (unless first (setq first (format "第 %d 行：%s" (line-number-at-pos) issue))))
           (org-museum--fold-lab-line))))
     changed (append issues nil))
    ;; Managed files already get a minibuffer warning from source sync.
    (when (and first
               (not (and (bound-and-true-p org-museum-source-sync-mode)
                         (org-museum-source-sync--managed-p buffer-file-name))))
      (message "已保存，实验检查未通过，%s" first))))

(defun org-museum--start-lab-check (changed snapshot)
  "Check one batch asynchronously. Ignore superseded or stale positions."
  (let* ((source (current-buffer))
         (tick (buffer-chars-modified-tick))
         (default-directory (file-name-directory org-museum--preview-script))
         (output (generate-new-buffer " *Museum experiment check*"))
         (payload (json-encode (list (cons 'changes (vconcat (mapcar #'cdr changed)))))))
    (condition-case err
        (progn
          (setq org-museum--pending-lab-check
                (make-process
                 :name "museum-experiments" :buffer output :noquery t
                 :connection-type 'pipe :coding 'utf-8-unix
                 :command (list (or (bound-and-true-p org-museum-source-sync-python) "python")
                                "-X" "utf8" (expand-file-name "lab_author.py"))
                 :sentinel
                 (lambda (proc _)
                   (when (memq (process-status proc) '(exit signal))
                     (unwind-protect
                         (when (buffer-live-p source)
                           (with-current-buffer source
                             (when (eq proc org-museum--pending-lab-check)
                               (setq org-museum--pending-lab-check nil)
                               (when (= tick (buffer-chars-modified-tick))
                                 (org-museum--apply-lab-result proc output changed snapshot)))))
                       (kill-buffer output))))))
          (process-send-string org-museum--pending-lab-check payload)
          (process-send-eof org-museum--pending-lab-check))
      (error (kill-buffer output) (signal (car err) (cdr err))))))

(defun org-museum--apply-lab-result (proc output changed snapshot)
  (condition-case nil
      (let ((issues (and (zerop (process-exit-status proc))
                         (with-current-buffer output
                           (alist-get 'issues (json-parse-string (buffer-string)
                                                                :object-type 'alist :null-object nil))))))
        (unless (and (vectorp issues) (= (length issues) (length changed)))
          (error "Invalid experiment check"))
        (save-match-data
          (save-excursion
            (save-restriction
              (widen)
              (org-museum--show-lab-issues changed issues))))
        (setq org-museum--saved-experiments snapshot))
    (error (message "已保存，实验检查未完成，请检查本地 Python 环境"))))

(defun org-museum--check-saved-experiments ()
  "Validate only changed inputs. Moving unchanged declarations is free."
  (when (and buffer-file-name (not (file-remote-p buffer-file-name)))
    (save-match-data
      (save-excursion
        (save-restriction
          (widen)
          (condition-case err
              (let* ((current (org-museum--experiments))
                     (snapshot (mapcar #'cdr current))
                     (previous (make-hash-table :test 'equal))
                     changed)
                (when-let* ((old org-museum--pending-lab-check))
                  (setq org-museum--pending-lab-check nil)
                  (when (process-live-p old) (delete-process old)))
                (dolist (key org-museum--saved-experiments)
                  (cl-incf (gethash key previous 0)))
                (dolist (item current)
                  (if (> (gethash (cdr item) previous 0) 0)
                      (cl-decf (gethash (cdr item) previous))
                    (push item changed)))
                ;; A referenced rule can change without a declaration edit.
                (when (or (file-readable-p (org-museum--sql-cache))
                          (save-excursion
                            (goto-char (point-min))
                            (re-search-forward "^# MUSEUM_SQL_REVIEW:\\|^\\* [A-I][0-9][0-9] · " nil t)))
                  (push (list (point-min) (cons 'sql t) (cons 'seen (vconcat (org-museum--sql-seen)))
                              (cons 'review (buffer-substring-no-properties (point-min) (point-max))))
                        changed))
                (when (org-museum--model-buffer-p)
                  (push (list (point-min)
                              (cons 'review (buffer-substring-no-properties (point-min) (point-max))))
                        changed))
                (if changed (org-museum--start-lab-check (nreverse changed) snapshot)
                  (setq org-museum--saved-experiments snapshot)))
            (error (message "已保存，实验检查未完成：%s" (error-message-string err)))))))))

(defun org-museum--enable-labs ()
  (add-hook 'org-cycle-tab-first-hook #'org-museum--toggle-lab-line -95 t)
  (when (and buffer-file-name (not (file-remote-p buffer-file-name)))
    (save-match-data
      (save-excursion
        (save-restriction
          (widen)
          (setq org-museum--saved-experiments (mapcar #'cdr (org-museum--experiments t)))))))
  (add-hook 'after-save-hook #'org-museum--check-saved-experiments nil t)
  (when (and (not noninteractive) buffer-file-name
             (not (file-remote-p buffer-file-name))
             (equal (file-name-base buffer-file-name) org-museum--model-index-id))
    (org-museum--check-saved-experiments)))

(add-hook 'org-mode-hook #'org-museum--enable-labs 91)

(defun org-museum--sql-cache ()
  ;; Never store SQL, data or results. No cache for unsaved scratch buffers.
  (when (and buffer-file-name (not (file-remote-p buffer-file-name)))
    (expand-file-name (concat "museum-sql/" (secure-hash 'sha256 (expand-file-name buffer-file-name)))
                      user-emacs-directory)))

(defun org-museum--sql-seen ()
  (let ((path (org-museum--sql-cache)))
    (when (and path (file-readable-p path))
      (with-temp-buffer
        (insert-file-contents path)
        (split-string (buffer-string) "\n" t)))))

(defun org-museum--confirm-sql-review (source tick item)
  (unless (buffer-live-p source) (user-error "原笔记已关闭"))
  (let ((items (if (vectorp item) (append item nil) (list item))))
    (with-current-buffer source
      (unless (= tick (buffer-chars-modified-tick))
        (user-error "笔记已修改，请重新复核"))
      (let ((path (org-museum--sql-cache)) digests)
        (save-restriction
          (widen)
          (save-excursion
            (atomic-change-group
              (dolist (entry (reverse items))
                (if-let* ((digest (alist-get 'digest entry)))
                    (push digest digests)
                  (goto-char (point-min))
                  (forward-line (alist-get 'line entry))
                  (when (eq t (alist-get 'replace entry))
                    (delete-region (point) (line-beginning-position 2)))
                  (insert (alist-get 'stamp entry) "\n")))
              (when (and digests path)
                (let* ((ids (mapcar (lambda (v) (car (split-string v ":"))) digests))
                       (seen (append digests
                                     (cl-remove-if (lambda (v) (member (car (split-string v ":")) ids))
                                                   (org-museum--sql-seen)))))
                  (make-directory (file-name-directory path) t)
                  (with-temp-file path (insert (mapconcat #'identity seen "\n"))))))))))
    (quit-window t)
    (message "已确认 %d 块，未自动保存笔记" (length items))))

(defun org-museum--sql-apply-expectation (source tick update)
  (unless (buffer-live-p source) (user-error "原笔记已关闭"))
  (with-current-buffer source
    (unless (= tick (buffer-chars-modified-tick)) (user-error "原文已变更，请重新复核"))
    (save-restriction
      (widen)
      (save-excursion
        (goto-char (point-min))
        (forward-line (1- (alist-get 'line update)))
        (unless (equal (buffer-substring-no-properties (point) (line-end-position))
                       (alist-get 'before update))
          (user-error "原预期不匹配"))
        (atomic-change-group
          (delete-region (point) (line-end-position))
          (insert (alist-get 'after update))))))
  (quit-window t)
  (message "预期已修改，尚未保存。请重新复核后确认记录"))

(defun org-museum--present-sql-review (source tick reply)
  (if-let* ((error-text (alist-get 'error reply)))
      (message "未更新记录：%s" error-text)
    (let* ((item (alist-get 'case reply)) (items (alist-get 'items reply))
           (name (if (listp item) (alist-get 'key item) "批量")))
      (pop-to-buffer (generate-new-buffer (format "*SQL 复核 %s*" (or name "批量"))))
      (insert (alist-get 'report reply))
      (goto-char (point-min))
      (special-mode)
      (setq-local header-line-format
                  (if (> (length items) 0)
                      (format " C-c C-c 确认 %d 块    q 退出    不修改预期" (length items))
                    " 无可写回记录    q 返回笔记"))
      (use-local-map (copy-keymap special-mode-map))
      (let ((update (alist-get 'update reply)))
        (when (consp update)
          (setq-local header-line-format " C-c C-u 采用建议预期，不标记通过    q 返回笔记")
          (local-set-key (kbd "C-c C-u")
                         (lambda () (interactive)
                           (org-museum--sql-apply-expectation source tick update)))))
      (when (> (length items) 0)
        (local-set-key (kbd "C-c C-c")
                       (lambda () (interactive)
                         (org-museum--confirm-sql-review source tick items)))))))

;;;###autoload
(defun org-museum-sql-impact ()
  "List saved SQL blocks using the selected shared fixture group."
  (interactive)
  (let* ((root (or (bound-and-true-p org-museum-source-sync-root)
                   (locate-dominating-file default-directory "museum.json")
                   (user-error "请在知识库中运行")))
         (reply (org-museum--author (list (cons 'impact (expand-file-name root)))))
         (choices (mapcar (lambda (g)
                            (cons (concat (symbol-name (car g)) " · "
                                          (mapconcat #'identity (cdr g) ", ")) (symbol-name (car g))))
                          (alist-get 'groups reply)))
         (group (cdr (assoc (completing-read "共享数据组：" choices nil t) choices))))
    (pop-to-buffer (get-buffer-create "*SQL 数据影响*"))
    (let ((inhibit-read-only t))
      (erase-buffer)
      (insert (format "%s · 按共享组保守列出，已保存文件，未执行 SQL\n\n" group))
      (dolist (row (append (alist-get 'items reply) nil))
        (when (equal group (alist-get 'group row))
          (let ((path (alist-get 'path row)) (line (alist-get 'line row)))
            (insert-text-button
             (format "%s  %s · 第 %d 行" (file-name-nondirectory (directory-file-name (file-name-directory path)))
                     (alist-get 'key row) line)
             'follow-link t 'action (lambda (_)
                                      (find-file path) (widen) (goto-char (point-min))
                                      (forward-line (1- line)) (org-show-context)))
            (insert "\n"))))
      (goto-char (point-min))
      (special-mode))))

;;;###autoload
(defun org-museum-sql-review-changes (&optional all)
  "Review pending blocks in this note. With prefix, rerun all."
  (interactive "P")
  (org-museum-sql-review t all))

;;;###autoload
(defun org-museum-sql-review (&optional batch all)
  "Review SQL in the local browser. Never save the note."
  (interactive)
  (save-restriction
    (widen)
    (let* ((source (current-buffer))
           (tick (buffer-chars-modified-tick))
           (default-directory (file-name-directory org-museum--preview-script))
           (log (generate-new-buffer " *SQL review*"))
           (proc (make-process
                  :name "museum-sql-review" :buffer log :noquery t
                  :connection-type 'pipe :coding 'utf-8-unix
                  :command (list (or (bound-and-true-p org-museum-source-sync-python) "python")
                                 "-X" "utf8" (expand-file-name "lab_author.py"))
                  :sentinel
                  (lambda (process _)
                    (when (memq (process-status process) '(exit signal))
                      (unwind-protect
                          (condition-case nil
                              (let ((reply (with-current-buffer log
                                             (json-parse-string (buffer-string) :object-type 'alist))))
                                (org-museum--present-sql-review source tick reply))
                            (error (message "未完成 SQL 复核，请检查本地环境")))
                        (kill-buffer log)))))))
      (process-send-string
       proc (json-encode
             (list (cons 'reviewSql t) (cons 'batch (and batch t)) (cons 'all (and all t))
                   (cons 'seen (vconcat (org-museum--sql-seen)))
                   (cons 'line (line-number-at-pos))
                   (cons 'emacs (expand-file-name invocation-name invocation-directory))
                   (cons 'source (buffer-substring-no-properties (point-min) (point-max))))))
      (process-send-eof proc)
      (message (if batch "正在逐块隔离复核 SQL…" "正在本地运行当前 SQL 案例…"))
      proc)))

(defun org-museum--author (args &optional locate)
  "Consult the local publisher over stdin without saving the note."
  (let* ((request (json-encode args))
         (default-directory (file-name-directory org-museum--preview-script))
         (coding-system-for-read 'utf-8-unix)
         (coding-system-for-write 'utf-8-unix)
         (reply
          (with-temp-buffer
            (insert request)
            (unless (zerop (call-process-region
                            (point-min) (point-max)
                            (or (bound-and-true-p org-museum-source-sync-python) "python")
                            t t nil "-X" "utf8" (expand-file-name "lab_author.py")))
              (user-error "无法调用实验校验器，请检查 Python 环境"))
            (json-parse-string (buffer-string) :object-type 'alist :null-object nil))))
    (when-let* ((err (alist-get 'error reply)))
      (when (and locate (alist-get 'line reply))
        (widen)
        (goto-char (point-min))
        (forward-line (1- (alist-get 'line reply)))
        (when (derived-mode-p 'org-mode) (org-show-context)))
      (user-error "%s" err))
    reply))

(defun org-museum--validate-note (&optional locate value)
  (let ((source (save-restriction (widen) (buffer-substring-no-properties (point-min) (point-max)))))
    (alist-get 'count (org-museum--author (list (cons 'source source) (cons 'value value)) locate))))

(defun org-museum--check-labs ()
  (let ((count (org-museum--validate-note t)))
    (unless (org-museum-sql-check)
      (message "整篇检查通过，%d 个实验（含表格），SQL 仅静态检查" count))))

(defvar-local org-museum--lab-draft nil)

(define-derived-mode org-museum-lab-mode text-mode "实验"
  "修改冒号后的内容，复制一行可添加数据。"
  (auto-fill-mode -1)
  (setq-local header-line-format " C-c C-p  预览    C-c C-c  校验并写回    C-c C-k  取消    复制行添加数据，列用 | 分隔"))

(defun org-museum--draft-value ()
  "Compile the entire form, including any lines outside a narrowing."
  (save-restriction
    (widen)
    (alist-get 'value
               (org-museum--author
                (list (cons 'kind (nth 4 org-museum--lab-draft))
                      (cons 'anchor (nth 5 org-museum--lab-draft))
                      (cons 'form (buffer-substring-no-properties (point-min) (point-max)))) t))))

(defun org-museum--preview-draft ()
  "Open the current form in the local preview without changing the source."
  (interactive)
  (let ((value (org-museum--draft-value)))
    (browse-url
     (org-museum--serve-preview
      (json-encode (list (cons 'anchor (nth 5 org-museum--lab-draft))
                         (cons 'value value))) 'lab))))

(defun org-museum--finish-lab ()
  (interactive)
  (cl-destructuring-bind (source tick pos edit _kind anchor) org-museum--lab-draft
    (let ((draft (current-buffer))
          (value (org-museum--draft-value)))
      (unless (buffer-live-p source) (user-error "原笔记已关闭，表单仍保留"))
      (with-current-buffer source
        (unless (and (derived-mode-p 'org-mode) (= tick (buffer-chars-modified-tick)))
          (user-error "原笔记已修改，请重新打开实验。表单仍保留"))
        (save-restriction
          (widen)
          (goto-char pos)
          (unless (and (bolp)
                       (if edit
                           (equal edit (org-element-property :value (org-element-at-point)))
                         (looking-at-p "^[ \t]*$")))
            (user-error "目标行不完整，已取消写回"))
          (let ((before (buffer-substring-no-properties (point-min) (point-max))))
            (condition-case err
                (atomic-change-group
                  (let ((target (copy-marker pos t)))
                    (unless (org-entry-get nil "CUSTOM_ID")
                      (org-entry-put nil "CUSTOM_ID" anchor))
                    (goto-char target)
                    (set-marker target nil))
                  (unless (or edit (looking-at-p "^[ \t]*$"))
                    (user-error "插入点发生变化，已取消写回"))
                  (delete-region (line-beginning-position) (line-end-position))
                  (insert "#+MUSEUM_LAB: " value)
                  (unless edit (save-excursion (insert "\n")))
                  (org-museum--validate-note nil value))
              (error
               ;; Atomic rollback advances the modification tick even when the text is identical.
               (when (equal before (buffer-substring-no-properties (point-min) (point-max)))
                 (let ((restored (buffer-chars-modified-tick)))
                   (with-current-buffer draft (setf (nth 1 org-museum--lab-draft) restored))))
               (signal (car err) (cdr err)))))))
      (with-current-buffer source (org-museum--fold-lab-line))
      (kill-buffer draft)
      (pop-to-buffer source)
      (message "实验已写回，笔记未保存。M-x org-museum-interactive-preview 可预览"))))

(define-key org-museum-lab-mode-map (kbd "C-c C-p") #'org-museum--preview-draft)
(define-key org-museum-lab-mode-map (kbd "C-c C-c") #'org-museum--finish-lab)
(define-key org-museum-lab-mode-map (kbd "C-c C-k") #'kill-current-buffer)

(defun org-museum--open-lab (kind &optional value)
  (when (org-before-first-heading-p) (user-error "请先在笔记中创建标题"))
  (let* ((source (current-buffer))
         (pos (line-beginning-position))
         (tick (buffer-chars-modified-tick))
         (existing (org-entry-get nil "CUSTOM_ID"))
         (reply (org-museum--author (list (cons 'kind kind) (cons 'value value))))
         (fixed (alist-get 'anchor reply))
         (anchor (or existing fixed (concat "lab-" (substring (replace-regexp-in-string "-" "" (org-id-uuid)) 0 12))))
         (type (alist-get 'kind reply)))
    (when (and existing fixed (not (equal fixed existing)))
      (user-error "该实验需要 CUSTOM_ID 为 %s，已保留原 ID" fixed))
    (unless (string-match-p "^[A-Za-z][A-Za-z0-9-]\\{0,63\\}$" anchor)
      (user-error "当前 CUSTOM_ID 不符合实验规则，请使用独立子标题"))
    (save-excursion
      (org-back-to-heading t)
      (let ((end (save-excursion (outline-next-heading) (point)))
            (case-fold-search t))
        (while (re-search-forward "^[ \t]*#\\+MUSEUM_LAB:" end t)
          (when (and (/= pos (line-beginning-position))
                     (org-museum--lab-keyword-p (org-element-at-point)))
            (user-error "本节已有实验，请在原声明行编辑或新建子标题")))))
    (pop-to-buffer (generate-new-buffer (format "*实验 · %s*" (car (rassoc type org-museum--lab-choices)))))
    (org-museum-lab-mode)
    (setq org-museum--lab-draft (list source tick pos value type anchor))
    (insert (alist-get 'form reply))
    (goto-char (point-min))
    (search-forward "：" nil t)
    (set-buffer-modified-p nil)
    (message "标题 ID 为 %s。%s" anchor
             (pcase type
               ("decision" "答案从 1 开始。可追加反例事实、反例答案序号、反例证据缺口。")
               ("rank" "规则 ASC 或 DESC") ("join" "规则 LEFT 或 INNER")
               ("mean" "币种 USDT 或 USDC，规则 GT")
               (_ "C-c C-p 预览，C-c C-c 写回，C-c C-k 取消")))))

(defun org-museum--manage-lab ()
  (pcase (completing-read "当前实验：" '("预览当前实验" "编辑实验" "检查整篇" "移除实验")
                          nil t nil nil "预览当前实验")
    ("预览当前实验" (org-museum-interactive-preview))
    ("编辑实验" (org-museum--open-lab nil (org-element-property :value (org-element-at-point))))
    ("检查整篇" (org-museum--check-labs))
    ("移除实验"
     (when (yes-or-no-p "仅删除当前实验声明，保留标题和 ID？")
       (delete-region (line-beginning-position) (line-beginning-position 2))))))

(defun org-museum--choose-insertion ()
  (let* ((tables (mapcar (lambda (item) (cons (concat "表格 · " (car item)) (cdr item)))
                         org-museum--table-choices))
         (choice (completing-read "插入实验：" (append tables org-museum--lab-choices
                                             (when (org-museum--model-buffer-p)
                                               '(("复核模型库")))
                                             '(("检查整篇")))
                                  nil t)))
    (cond ((equal choice "检查整篇") (org-museum--check-labs))
          ((equal choice "复核模型库") (org-museum-model-review))
          ((assoc choice tables) (org-museum--insert-or-remove-table (cdr (assoc choice tables))))
          ((assoc choice org-museum--lab-choices)
           (org-museum--open-lab (cdr (assoc choice org-museum--lab-choices))))
          (t (user-error "未选择实验")))))

;;;###autoload
(defun org-museum-interactive (&optional kind manage)
  "空行创建实验，在声明行、SQL 或表格中管理。加 C-u 检查整篇。"
  (interactive (list nil (if current-prefix-arg 'check t)))
  (unless (derived-mode-p 'org-mode) (user-error "请在 Org 笔记中操作"))
  (cond
   ((eq manage 'check) (org-museum--check-labs))
   ((and (buffer-narrowed-p)
         (let ((start (line-beginning-position)) (end (line-end-position)))
           (save-restriction
             (widen)
             (or (/= start (line-beginning-position)) (/= end (line-end-position))))))
    (user-error "请先展开被截断的行"))
   ((and manage (org-museum-sql--at-point)) (org-museum-sql))
   ((and manage
         (save-excursion
           (beginning-of-line)
           (let ((case-fold-search t))
             (looking-at-p "^[ \t]*#\\+MUSEUM_LAB:")))
         (org-museum--lab-keyword-p (org-element-at-point)))
    (org-museum--manage-lab))
   (t
    (when (org-in-block-p '("src" "example" "export" "comment"))
      (user-error "请在代码块外操作"))
    (when (and kind (not (rassoc kind org-museum--table-choices))) (user-error "未知实验"))
    (let* ((case-fold-search t)
           (start (and manage (org-museum--table-marker))))
      (cond (start (org-museum--manage-table start))
            ((and manage (save-excursion (beginning-of-line) (looking-at-p "^[ \t]*$")))
             (org-museum--choose-insertion))
            (t (org-museum--insert-or-remove-table kind)))))))

(defun org-museum--insert-or-remove-table (kind)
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
       (t (user-error "请将光标放在数值列、声明行或空行")))))

(defun org-museum--rule-tool (argument &optional article parameter)
  "Run the same trusted registry reader used for publishing."
  (let ((script (expand-file-name "rule_lab.py" (file-name-directory org-museum--preview-script)))
        (coding-system-for-read 'utf-8)
        (coding-system-for-write 'utf-8-unix))
    (with-temp-buffer
      (when article (insert article))
      (unless (equal 0 (apply #'call-process-region (point-min) (point-max)
                              (or (bound-and-true-p org-museum-source-sync-python) "python")
                              t '(t t) nil "-X" "utf8" script argument
                              (cond (parameter (list parameter))
                                    (article '("--article")))))
        (user-error "规则校验失败 %s" (car (last (split-string (buffer-string) "\n" t)))))
      (buffer-string))))

(defun org-museum--choose-rule ()
  (let* ((choices
          (mapcar (lambda (line)
                    (pcase-let ((`(,key ,title) (split-string line "\t")))
                      (cons (format "%s · %s" key title) key)))
                  (split-string (org-museum--rule-tool "--list") "[\r\n]+" t)))
         (label (completing-read "教学规则 " choices nil t)))
    (cdr (assoc label choices))))

(defvar org-museum--inline-preview-buffer nil)

(defun org-museum--inline-rule-preview ()
  "Validate the complete article and show the selected rule without evaluating Lisp."
  (let* ((preview (if (buffer-live-p org-museum--inline-preview-buffer)
                      org-museum--inline-preview-buffer
                    (setq org-museum--inline-preview-buffer
                          (generate-new-buffer "*Museum 规则预览*"))))
         (text (condition-case err
                   (org-museum--rule-tool
                    "--preview" (buffer-substring-no-properties (point-min) (point-max))
                    (number-to-string (line-number-at-pos)))
                 (user-error
                  (when (buffer-live-p preview) (kill-buffer preview))
                  (signal (car err) (cdr err))))))
    (with-current-buffer preview
      (let ((inhibit-read-only t))
        (erase-buffer)
        (insert text)
        (goto-char (point-min))
        (special-mode)))
    (display-buffer preview)))

;;;###autoload
(defun org-museum-rule-inline (&optional key)
  "Insert KEY on a blank Org line, or check and preview the current Lisp rule.
With a prefix, start an independent composition from the selected template.
The marked block is parsed as data by the publisher.  Babel is never invoked."
  (interactive (list (when current-prefix-arg 'compose)))
  (unless (derived-mode-p 'org-mode) (user-error "请在 Org 正文使用"))
  (save-restriction
    (widen)
    (let ((case-fold-search t))
      (cond
       ((org-in-block-p '("src" "example" "export"))
        (unless (save-excursion
                  (beginning-of-line)
                  (or (looking-at-p "[ \t]*#\\+begin_src\\b")
                      (re-search-backward "^[ \t]*#\\+begin_src\\b" nil t))
                  (looking-at-p "[ \t]*#\\+begin_src[ \t]+lisp[ \t]+:museum[ \t]+interactive\\b"))
          (user-error "请在标有 :museum interactive 的 Lisp 规则块内预览"))
        (org-museum--inline-rule-preview))
       ((save-excursion (beginning-of-line) (looking-at-p "[ \t]*$"))
        (barf-if-buffer-read-only)
        (when (eq key 'compose)
          (setq key (concat "custom_" (org-museum--choose-rule))))
        (setq key (or key (org-museum--choose-rule)))
        (unless (and key (string-match-p "\\`[a-z][a-z0-9_]*\\'" key))
          (user-error "无效的规则标识"))
        (let ((block (string-trim-right (org-museum--rule-tool "--template" nil key))))
          (atomic-change-group
            (beginning-of-line)
            (unless (or (bobp) (save-excursion (forward-line -1) (looking-at-p "[ \t]*$")))
              (insert "\n"))
            (save-excursion (insert block "\n"))
            (forward-line 1))
          (message (if (string-prefix-p "custom_" key)
                       "修改自拟标题和条件，在块内再次运行 M-x org-museum-rule-inline 核验"
                     "再次运行 M-x org-museum-rule-inline 核验。新组合可在空行用 C-u M-x org-museum-rule-inline"))))
       (t (user-error "请在正文空行插入，或在交互规则块内预览"))))))

(defun org-museum-rule-atoms ()
  "Open the local curated atom and rule tables."
  (interactive)
  (find-file (expand-file-name "../resources/labs/atoms.org"
                               (file-name-directory org-museum--preview-script))))

(defun org-museum-rule (&optional choice)
  "Insert a registered rule on a blank line, or validate an existing reference."
  (interactive (list 'ask))
  (unless (derived-mode-p 'org-mode) (user-error "请在 Org 正文使用"))
  (let* ((case-fold-search t)
         (existing (save-excursion
                     (beginning-of-line)
                     (when (looking-at "[ \t]*#\\+MUSEUM_RULE:[ \t]*\\(.*\\)$")
                       (string-trim (match-string-no-properties 1)))))
         (key (or existing (if (eq choice 'ask) (org-museum--choose-rule)
                             (or choice "withdrawal")))))
    (unless (or existing (and (not (org-in-block-p '("src" "example" "export")))
                              (save-excursion (beginning-of-line) (looking-at-p "[ \t]*$"))))
      (user-error "请在正文空行插入"))
    (unless existing
      (save-excursion
        (goto-char (point-min))
        (when (re-search-forward (concat "^[ \t]*#\\+MUSEUM_RULE:[ \t]*" (regexp-quote key) "[ \t]*$") nil t)
          (user-error "本文已引用此规则"))))
    (unless (and key (string-match-p "\\`[a-z][a-z0-9_]*\\'" key))
      (user-error "无效的规则标识"))
    (org-museum--rule-tool key (buffer-substring-no-properties (point-min) (line-beginning-position)))
    (unless existing
      (beginning-of-line)
      (unless (or (bobp) (save-excursion (forward-line -1) (looking-at-p "[ \t]*$")))
        (insert "\n"))
      (insert "#+MUSEUM_RULE: " key "\n"))
    (message "规则校验通过 %s" key)))

;;;###autoload
(defun org-museum-rule-check (&optional all)
  "Cross-check the current Org rule with native DuckDB, or all rules with prefix."
  (interactive "P")
  (let* ((case-fold-search t)
         (key (unless all
                (save-excursion
                  (beginning-of-line)
                  (unless (looking-at "[ \t]*#\\+MUSEUM_RULE:[ \t]*\\([a-z][a-z0-9_]*\\)[ \t]*$")
                    (user-error "请将光标放在 MUSEUM_RULE 行，或用 C-u 核对全部规则"))
                  (match-string-no-properties 1))))
         (script (expand-file-name "../test/rule_sql_oracle.py"
                                   (file-name-directory org-museum--preview-script)))
         (coding-system-for-read 'utf-8-unix)
         (coding-system-for-write 'utf-8-unix))
    (when key (org-museum-rule key))
    (let ((result (get-buffer-create "*Museum 规则核验*")))
      (with-current-buffer result
        (let ((inhibit-read-only t))
          (erase-buffer)
          (insert "本地 DuckDB · 核对已保存的注册表、Org 反例与自动边界样本\n\n")
          (unless (zerop (apply #'call-process
                                (or (bound-and-true-p org-museum-source-sync-python) "python")
                                nil '(t t) nil "-X" "utf8" script (and key (list key))))
            (insert "\n未通过，请检查上方差异和本地 Python DuckDB、Node 环境。"))
          (goto-char (point-min))
          (special-mode)))
      (display-buffer result))))

(provide 'org-museum-interactive)
;;; org-museum-interactive.el ends here
