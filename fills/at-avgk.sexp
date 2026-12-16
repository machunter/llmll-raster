;; The bodies of holed/at-avgk.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?avg-k-body
(mod (+ (- (bytes-get buf k) (/ (+ (bytes-get buf (- k c)) (bytes-get buf (- k s))) 2)) 256) 256)
