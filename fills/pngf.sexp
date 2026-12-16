;; The bodies of holed/pngf.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?paeth-v-body
(let [(pa (if (>= b c) (- b c) (- c b)))
      (pb (if (>= a c) (- a c) (- c a)))
      (pc (if (>= (+ a b) (* 2 c)) (- (+ a b) (* 2 c)) (- (* 2 c) (+ a b))))]
  (if (and (<= pa pb) (<= pa pc))
      a
      (if (<= pb pc) b c)))

;; ?avg-v-body
(/ (+ a b) 2)

;; ?filt-v-body
(mod (+ (- x p) 256) 256)

;; ?recon-v-body
(mod (+ f p) 256)
