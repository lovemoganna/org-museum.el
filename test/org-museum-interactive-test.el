;;; org-museum-interactive-test.el --- Table authoring -*- lexical-binding: t; -*-
(require 'ert)
(require 'org-museum-interactive)
(ert-deftest museum-average-example-toggle ()
  (with-temp-buffer
    (org-mode)
    (org-museum-average)
    (let ((before (buffer-string)))
      (org-museum-average)
      (should (string-prefix-p "| 数值 |" (buffer-string)))
      (org-museum-average)
      (should (equal before (buffer-string))))))
(ert-deftest museum-average-multiple-columns ()
  (with-temp-buffer
    (org-mode)
    (insert "* 内容\n| 姓名 | 分数 |\n|------+------|\n| 甲 | 14 |\n| 乙 | NULL |\n")
    (search-backward "14")
    (let ((before (buffer-string)))
      (org-museum-average)
      (should (string-match-p (regexp-quote "#+MUSEUM_INTERACTIVE: average 分数\n") (buffer-string)))
      (org-museum-average)
      (should (equal before (buffer-string))))))
(ert-deftest museum-average-leaves-invalid-table-alone ()
  (dolist (text '("| 文本 |\n| A |\n| B |" "#+begin_src text\n| 列 |\n| 3 |\n| 2 |\n#+end_src"))
    (with-temp-buffer
      (org-mode) (insert text) (goto-char 1) (forward-line 1)
      (should-error (org-museum-average) :type 'user-error)
      (should (equal (buffer-string) text)))))
(ert-deftest museum-average-native-recompute ()
  (with-temp-buffer
    (org-mode)
    (insert "#+MUSEUM_INTERACTIVE: average 余额\n| 名称 | 余额 |\n| 甲 | 100 |\n| 乙 | 200 |\n| 丙 | NULL |\n")
    (goto-char 1)
    (let ((before (buffer-string)) result)
      (cl-letf (((symbol-function 'message) (lambda (fmt &rest args)
                                               (setq result (apply #'format fmt args)))))
        (org-ctrl-c-ctrl-c)
        (should (string-match-p "300 ÷ 2 = 150" result))
        (should (equal (buffer-string) before))
        (search-forward "NULL")
        (replace-match "0")
        (goto-char 1)
        (org-ctrl-c-ctrl-c)
        (should (string-match-p "300 ÷ 3 = 100" result))))))
(ert-deftest museum-table-summary-and-rank ()
  (dolist (entry '(("summary" . "非空行数 3，合计 260，最小值 80，最大值 90")
                   ("rank" . "1/1/1，2/1/1，3/3/2，—")))
    (with-temp-buffer
      (org-mode)
      (insert "| 成绩 |\n|------|\n| 90 |\n| 90 |\n| 80 |\n| NULL |\n")
      (goto-char 1)
      (let ((before (buffer-string)))
        (org-museum-interactive (car entry))
        (goto-char 1)
        (should (string-match-p (regexp-quote (cdr entry)) (org-museum--interactive-preview)))
        (org-museum-interactive)
        (should (equal before (buffer-string)))))))
(ert-deftest museum-table-chooser ()
  (with-temp-buffer
    (org-mode)
    (cl-letf (((symbol-function 'completing-read) (lambda (&rest _) "并列排名  rank")))
      (org-museum-interactive)
      (should (string-prefix-p "#+MUSEUM_INTERACTIVE: rank\n" (buffer-string)))
      (should-error (org-museum-average) :type 'user-error)
      (org-museum-interactive)
      (should (string-prefix-p "| 成绩 |" (buffer-string))))))
(ert-deftest museum-table-explicit-examples ()
  (dolist (entry '(("group" . "CNY：2 行，非空 2，合计 300，均值 150.00；USD：1 行，非空 1，合计 50，均值 50.00")
                   ("join" . "LEFT JOIN：4 行，未匹配 2 行，额外匹配 1 行，合计 220")
                   ("condition" . "成绩 >= 60：假，真，未知")))
    (with-temp-buffer
      (org-mode)
      (org-museum-interactive (car entry))
      (let ((before (buffer-string)))
        (save-excursion
          (goto-char 1)
          (should (equal (org-museum--interactive-preview) (cdr entry))))
        (should (equal before (buffer-string)))
        (org-museum-interactive)
        (should (string-prefix-p "|" (buffer-string)))
        (org-museum-interactive (car entry))
        (should (equal before (buffer-string)))))))
(ert-deftest museum-table-null-and-condition-boundaries ()
  (dolist (entry '(("group\n|键|数|\n|null|NULL|\n|NULL|NULL|" . "NULL：2 行，非空 0，合计 NULL，均值 NULL")
                   ("join\n|键|值|\n|null|0|\n\n|键|名|\n|NULL|A|" . "LEFT JOIN：1 行，未匹配 1 行，额外匹配 0 行，合计 0")
                   ("condition -2 成绩\n|姓名|成绩|\n|甲|-2|\n|乙|-3|" . "成绩 >= -2：真，假")
                   ("condition 0\n|值|\n|0|" . "值 >= 0：真")))
    (with-temp-buffer
      (org-mode)
      (insert "#+MUSEUM_INTERACTIVE: " (car entry))
      (goto-char 1)
      (should (equal (org-museum--interactive-preview) (cdr entry))))))
(ert-deftest museum-table-invalid-pair-and-threshold ()
  (dolist (text '("join\n|键|值|\n|A|1|"
                  "join\n|键|值|\n|A|1|\n\n|键|标签|\n|A|a  b|"
                  "group\n|键|值|\n|<x>|2|"
                  "group\n|键|键|\n|A|2|"
                  "group\n|键|值|\n|A|x|"
                  "group extra\n|键|值|\n|A|2|"
                  "condition\n|值|\n|1|"
                  "condition NULL\n|值|\n|1|"
                  "condition 1000001\n|值|\n|1|"))
    (with-temp-buffer
      (org-mode)
      (insert "#+MUSEUM_INTERACTIVE: " text)
      (goto-char 1)
      (should-error (org-museum--interactive-preview) :type 'user-error))))
(ert-deftest museum-condition-selects-current-column ()
  (with-temp-buffer
    (org-mode)
    (insert "|姓名|成绩|\n|甲|90|")
    (search-backward "90")
    (org-museum-interactive "condition")
    (should (string-prefix-p "#+MUSEUM_INTERACTIVE: condition 60 成绩\n" (buffer-string)))))

(ert-deftest museum-manage-experiment-in-place ()
  (with-temp-buffer
    (org-mode)
    (let ((table "|甲|乙|\n|1|2|\n|3|4|\n")
          (answers '("切换组件" "条件判断  condition" "乙" "修改参数" "甲" "移除实验"))
          (limits '("0" "-2")))
      (insert "#+MUSEUM_INTERACTIVE: average 甲\n" table)
      (search-backward "4")
      (cl-letf (((symbol-function 'completing-read) (lambda (&rest _) (pop answers)))
                ((symbol-function 'read-string) (lambda (&rest _) (pop limits))))
        (call-interactively #'org-museum-interactive)
        (should (equal (buffer-string) (concat "#+MUSEUM_INTERACTIVE: condition 0 乙\n" table)))
        (call-interactively #'org-museum-interactive)
        (should (equal (buffer-string) (concat "#+MUSEUM_INTERACTIVE: condition -2 甲\n" table)))
        (call-interactively #'org-museum-interactive)
        (should (equal (buffer-string) table))))))

(ert-deftest museum-invalid-switch-preserves-source ()
  (with-temp-buffer
    (org-mode)
    (insert "#+MUSEUM_INTERACTIVE: group\n|组|值|\n|A|1|\n|B|错|")
    (goto-char 1)
    (let ((before (buffer-string)))
      (cl-letf (((symbol-function 'completing-read) (lambda (&rest _) "值")))
        (should (string-match-p "数据第 2 行，第 2 列 值"
                                (error-message-string
                                 (should-error (org-museum--edit-table "rank" nil)
                                               :type 'user-error)))))
      (should (equal before (buffer-string))))))

(ert-deftest museum-preview-join-isolated ()
  (with-temp-buffer
    (org-mode)
    (let ((pair "#+MUSEUM_INTERACTIVE: join\n|键|金额|\n|A|9|\n\n|键|标签|\n|A|甲|\n")
          captured)
      (insert "private\n" pair "\n* private\n")
      (search-backward "甲")
      (cl-letf (((symbol-function 'browse-url) #'ignore)
                ((symbol-function 'org-museum--serve-table) (lambda (s) (setq captured s))))
        (org-museum-interactive-preview)
        (should (equal pair captured))))))

(ert-deftest museum-preview-local-server ()
  (let (org-museum--preview-process)
    (unwind-protect
        (let* ((url (org-museum--serve-table "#+MUSEUM_INTERACTIVE: average\n|金额|\n|1|\n|2|\n"))
               (page (url-retrieve-synchronously url t t 5)))
          (unwind-protect
              (with-current-buffer page
                (goto-char 1)
                (should (search-forward "data-museum-lab=\"{&quot;" nil t))
                (should (search-forward "table-average-1" nil t)))
            (when page (kill-buffer page))))
      (when (process-live-p org-museum--preview-process)
        (delete-process org-museum--preview-process)))))

(ert-deftest museum-tab-completes-keyword-operation-and-column ()
  (with-temp-buffer
    (org-mode)
    (insert "  #+mu\n|姓名|实际 金额|\n|甲|1|\n|乙|3|")
    (goto-char 1) (end-of-line)
    (org-cycle)
    (should (looking-back "MUSEUM_INTERACTIVE: " (line-beginning-position)))
    (should (= (length (nth 2 (org-museum--experiment-capf))) 6))
    (insert "av")
    (org-cycle)
    (insert "实")
    (org-cycle)
    (should (equal (buffer-substring 1 (point)) "  #+MUSEUM_INTERACTIVE: average 实际 金额"))
    (should (string-match-p "4 ÷ 2" (org-museum--interactive-preview)))))

(ert-deftest museum-tab-condition-with-threshold ()
  (with-temp-buffer
    (org-mode)
    (insert "#+MUSEUM_INTERACTIVE: con\n|ID|成绩|\n|A|0|")
    (goto-char 1) (end-of-line)
    (org-cycle)
    (cl-letf (((symbol-function 'read-string) (lambda (&rest _) "-2")))
      (org-cycle))
    (cl-letf (((symbol-function 'completing-read) (lambda (&rest _) "成绩")))
      (org-cycle))
    (should (equal (buffer-substring 1 (point)) "#+MUSEUM_INTERACTIVE: condition -2 成绩"))
    (should (string-match-p "真" (org-museum--interactive-preview)))))

(ert-deftest museum-completion-ignores-non-directives ()
  (dolist (text '("正文" "#+TITLE: hello" "#+MULTI" "|甲|乙|" "#+begin_src org\n#+mu"
                  "#+begin_example\n#+MUSEUM_INTERACTIVE: av" "#+begin_comment\n#+mu"
                  "#+begin_export html\n#+mu"))
    (with-temp-buffer
      (org-mode)
      (insert text)
      (save-excursion (insert "\n#+end_" (or (cadr (split-string (car (split-string text "\n")) "_")) "")))
      (should-not (org-museum--experiment-tab))
      (should-not (org-museum--experiment-capf)))))

(ert-deftest museum-completion-filters-ambiguous-fields ()
  (with-temp-buffer
    (org-mode)
    (insert "#+MUSEUM_INTERACTIVE: rank \n|金额|金额|NULL|3|净额|")
    (goto-char 1) (end-of-line)
    (should (equal (nth 2 (org-museum--experiment-capf)) '("净额")))))

(ert-deftest museum-tab-keeps-parameterless-declarations ()
  (dolist (op '("group" "join" "summary" "average" "rank"))
    (with-temp-buffer
      (org-mode)
      (insert "#+MUSEUM_INTERACTIVE: " op "\n|值|\n|0|\n|1|")
      (goto-char 1) (end-of-line)
      (let ((before (buffer-string)))
        (org-cycle)
        (should (equal before (buffer-string)))))))

(ert-deftest museum-tab-preserves-ordinary-table-navigation ()
  (with-temp-buffer
    (org-mode)
    (insert "| A | B |\n| 1 | 2 |\n")
    (goto-char 3)
    (org-cycle)
    (should (= (org-table-current-column) 2))))

(ert-deftest museum-completion-no-implicit-threshold ()
  (with-temp-buffer
    (org-mode)
    (insert "#+MUSEUM_INTERACTIVE: condition ")
    (let ((before (buffer-string)))
      (cl-letf (((symbol-function 'read-string) (lambda (&rest _) "1000001")))
        (should-error (org-cycle) :type 'user-error))
      (should (equal before (buffer-string))))))

(ert-deftest museum-self-insert-shows-hint-only-on-declaration ()
  (with-temp-buffer
    (org-mode)
    (let ((last-command-event 32) shown)
      (cl-letf (((symbol-function 'message)
                 (lambda (fmt &rest args) (setq shown (apply #'format fmt args)))))
        (insert "正文 ")
        (org-museum--experiment-hint)
        (should-not shown)
        (insert "\n#+MUSEUM_INTERACTIVE: condition ")
        (org-museum--experiment-hint)
        (should (string-match-p "阈值" shown))))))

(ert-deftest museum-preview-lab-section-boundaries ()
  (with-temp-buffer
    (org-mode)
    (insert "* private\n:PROPERTIES:\n:CUSTOM_ID: own\n:END:\n"
            "#+begin_example\n#+MUSEUM_LAB: fake\n#+end_example\n"
            "private prose\n#+museum_lab: {\"draft\":1}\n\n"
            "** Child\n:PROPERTIES:\n:CUSTOM_ID: other\n:END:\n#+MUSEUM_LAB: other\n")
    (goto-char 1)
    (let ((before (buffer-string)) captured)
      (cl-letf (((symbol-function 'browse-url) #'ignore)
                ((symbol-function 'org-museum--serve-preview)
                 (lambda (text kind)
                   (should (eq kind 'lab))
                   (push (json-read-from-string text) captured)
                   "http://127.0.0.1/preview")))
        (org-museum-interactive-preview)
        (search-forward "draft")
        (call-interactively #'org-museum-interactive)
        (should (= 2 (length captured)))
        (dolist (item captured)
          (should (equal (alist-get 'anchor item) "own"))
          (should (equal (alist-get 'value item) "{\"draft\":1}")))
        (should (equal before (buffer-string)))
        (forward-line 1)
        (cl-letf (((symbol-function 'org-museum--insert-or-remove-table) (lambda (_) 'insert)))
          (should (eq 'insert (call-interactively #'org-museum-interactive))))))))

(ert-deftest museum-preview-lab-rejects-ambiguous-section ()
  (dolist (text '("* No id\n#+MUSEUM_LAB: {}\n"
                  "* Plan\nDEADLINE: <2026-01-01 Thu>\n:PROPERTIES:\n:CUSTOM_ID: test\n:END:\n#+MUSEUM_LAB: {}\n"
                  "* Parent\n** Child\n:PROPERTIES:\n:CUSTOM_ID: test\n:END:\n#+MUSEUM_LAB: {}\n"
                  "* Two\n:PROPERTIES:\n:CUSTOM_ID: test\n:END:\n#+MUSEUM_LAB: {}\n#+MUSEUM_LAB: {}\n"))
    (with-temp-buffer
      (org-mode)
      (insert text)
      (goto-char 1)
      (cl-letf (((symbol-function 'org-museum--serve-preview)
                 (lambda (&rest _) (ert-fail "Sent an invalid section"))))
        (should-error (org-museum-interactive-preview) :type 'user-error)))))
