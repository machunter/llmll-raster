;; The bodies of holed/at-pngf.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?none-at-body
(if (= (mod i (+ s 1)) 0)
  0
  (let [[k (- (- i (/ i (+ s 1))) 1)]]
    (if (and (>= k 0) (< k (bytes-length buf)))
      (bytes-get buf k)
      0)))

;; ?sub-at-body
(let [[m (mod i (+ s 1))] [j (- (- i (/ i (+ s 1))) 1)]]
  (if (= m 0)
    1
    (if (and (>= j 0) (< j (bytes-length buf)))
      (if (<= m c)
        (bytes-get buf j)
        (if (and (>= (- j c) 0) (< (- j c) (bytes-length buf)))
          (mod (+ (- (bytes-get buf j) (bytes-get buf (- j c))) 256) 256)
          0))
      0)))

;; ?up-at-body
(if (= (mod i (+ s 1)) 0)
  2
  (if (< i (+ s 1))
    (if (and (>= (- (- i (/ i (+ s 1))) 1) 0) (< (- (- i (/ i (+ s 1))) 1) (bytes-length buf)))
      (bytes-get buf (- (- i (/ i (+ s 1))) 1))
      0)
    (if (and (>= (- (- (- i (/ i (+ s 1))) 1) s) 0) (< (- (- i (/ i (+ s 1))) 1) (bytes-length buf)))
      (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) 256) 256)
      0)))
