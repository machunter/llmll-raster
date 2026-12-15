;; The bodies of holed/at-avg.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?avg-at-body
(if (= (mod i (+ s 1)) 0)
  3
  (if (< i (+ s 1))
    (if (<= (mod i (+ s 1)) c)
      (bytes-get buf (- (- i (/ i (+ s 1))) 1))
      (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (/ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) 2)) 256) 256))
    (if (<= (mod i (+ s 1)) c)
      (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (/ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) 2)) 256) 256)
      (at-avgk.avg-k buf s c (- (- i (/ i (+ s 1))) 1)))))
