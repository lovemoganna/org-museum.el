;;; org-museum-interactive.el --- Explicit inline table experiments -*- lexical-binding: t; -*-
(require 'org)
(require 'org-table)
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
          (when (and (eq (org-element-type element) 'keyword)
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

(defun org-museum--preview-sql (block)
  (let* ((options (org-museum-sql--read block))
         (body (org-element-property :value block))
         (case-fold-search t)
         (payload (json-encode
                   (list (cons 'sql (org-remove-indentation body))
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

;;;###autoload
(defun org-museum-interactive (&optional kind manage)
  "在 SQL 或表格中管理实验，在 MUSEUM_LAB 声明行预览。空行插入例表，声明行按 C-c C-c 复算。"
  (interactive (list nil t))
  (unless (derived-mode-p 'org-mode) (user-error "请在 Org 笔记中操作"))
  (cond
   ((and manage (org-museum-sql--at-point)) (org-museum-sql))
   ((and manage
         (save-excursion
           (beginning-of-line)
           (let ((case-fold-search t))
             (looking-at-p "^[ \t]*#\\+MUSEUM_LAB:")))
         (eq (org-element-type (org-element-at-point)) 'keyword))
    (org-museum-interactive-preview))
   (t
    (when (org-in-block-p '("src" "example" "export" "comment"))
      (user-error "请在代码块外操作"))
    (when (and kind (not (rassoc kind org-museum--table-choices))) (user-error "未知实验"))
    (let* ((case-fold-search t)
           (start (and manage (org-museum--table-marker))))
      (if start (org-museum--manage-table start)
        (org-museum--insert-or-remove-table kind))))))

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

(provide 'org-museum-interactive)
;;; org-museum-interactive.el ends here
