;; The bodies of holed/at-paethr.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?paethr-at-body
(let [(m (mod i (+ s 1)))
      (k (- (- i (/ i (+ s 1))) 1))
      (n (bytes-length buf))
      (kx (if (and (>= k 0) (< k n)) k 0))
      (ka (if (and (>= (- k c) 0) (< (- k c) n)) (- k c) 0))
      (kb (if (and (>= (- k s) 0) (< (- k s) n)) (- k s) 0))
      (kc (if (and (>= (- (- k s) c) 0) (< (- (- k s) c) n)) (- (- k s) c) 0))
      (x (bytes-get buf kx))
      (ra (bytes-get buf ka))
      (rb (bytes-get buf kb))
      (rc (bytes-get buf kc))
      (a (if (> m c) ra 0))
      (b (if (>= i (+ s 1)) rb 0))
      (cc (if (and (> m c) (>= i (+ s 1))) rc 0))
      (p (pngf.paeth-v a b cc))
      (f (pngf.filt-v x p))
      (out (if (= m 0) 4 f))]
  out)
