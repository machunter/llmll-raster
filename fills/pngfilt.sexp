;; The bodies of holed/pngfilt.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?filter-body
(if (= ft 0)
  (bytes-tabulate (* h (+ s 1)) at-pngf.none-at buf s h c)
  (if (= ft 1)
    (bytes-tabulate (* h (+ s 1)) at-pngf.sub-at buf s h c)
    (if (= ft 2)
      (bytes-tabulate (* h (+ s 1)) at-pngf.up-at buf s h c)
      (if (= ft 3)
        (bytes-tabulate (* h (+ s 1)) at-avg.avg-at buf s h c)
        (bytes-tabulate (* h (+ s 1)) at-paethr.paethr-at buf s h c)))))
