;; The bodies of holed/pngunf.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?unfilter-body refine
(unf-lines f s h c (bytes-make (* s h) 0) 0 0 1)
;; spawn
(def-shell unf-lines [f: bytes s: int h: int c: int buf: bytes r: int o: int fo: int] -> bytes
  (pre (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (<= r h) (and (>= o 0) (and (>= fo 1) (and (or (= r 0) (>= o s)) (= (- (bytes-length f) fo) (+ (- (bytes-length buf) o) (- (- h r) 1))))))))))))
  (post (and (or (= (bytes-length result) 0) (= (bytes-length result) (bytes-length buf))) (and (=> (or (>= r h) (< (- (bytes-length buf) o) s)) (= (bytes-length result) (bytes-length buf))) (and (=> (and (< r h) (and (>= (- (bytes-length buf) o) s) (> (bytes-get f (- fo 1)) 4))) (= (bytes-length result) 0)) (=> (and (= r (- h 1)) (and (>= (- (bytes-length buf) o) s) (<= (bytes-get f (- fo 1)) 4))) (= (bytes-length result) (bytes-length buf)))))))
  (decreases (- h r))
  ?unf-lines-body)
;; ?unf-lines-body refine
(if (or (>= r h) (< (- (bytes-length buf) o) s))
  buf
  (let [(t (bytes-get f (- fo 1)))]
    (if (> t 4)
      (bytes-make 0 0)
      (let [(b2 (unf-row f s c buf t fo o r (- s 1)))]
        (unf-lines f s h c b2 (+ r 1) (+ o s) (+ fo (+ s 1)))))))
;; spawn
(def-shell unf-row [f: bytes s: int c: int buf: bytes t: int fo: int o: int r: int i: int] -> bytes
  (pre (and (>= s 1) (and (or (= c 1) (= c 3)) (and (>= t 0) (and (<= t 4) (and (>= o 0) (and (<= (+ o s) (bytes-length buf)) (and (>= fo 0) (and (<= (+ fo s) (bytes-length f)) (and (>= r 0) (and (or (= r 0) (>= o s)) (and (>= i (- 0 1)) (< i s)))))))))))))
  (post (and (= (bytes-length result) (bytes-length buf)) (and (=> (and (>= i 0) (= t 0)) (= (bytes-get result (+ o i)) (bytes-get f (+ fo i)))) (and (=> (and (>= i 0) (and (= t 1) (>= i c))) (= (bytes-get result (+ o i)) (mod (+ (bytes-get f (+ fo i)) (bytes-get result (- (+ o i) c))) 256))) (and (=> (and (>= i 0) (and (= t 1) (< i c))) (= (bytes-get result (+ o i)) (bytes-get f (+ fo i)))) (and (=> (and (>= i 0) (and (= t 2) (>= r 1))) (= (bytes-get result (+ o i)) (mod (+ (bytes-get f (+ fo i)) (bytes-get result (- (+ o i) s))) 256))) (=> (and (>= i 0) (and (= t 2) (= r 0))) (= (bytes-get result (+ o i)) (bytes-get f (+ fo i))))))))))
  (decreases (+ i 1))
  ?unf-row-body)
;; ?unf-row-body
(if (< i 0)
  buf
  (let [(b2 (unf-row f s c buf t fo o r (- i 1)))]
    (let [(p (+ o i))
          (fb (bytes-get f (+ fo i)))
          (ga (max 0 (min 1 (+ (- i c) 1))))
          (gb (min 1 r))]
      (let [(a (min (bytes-get b2 (max 0 (- p c))) (* 255 ga)))
            (b (min (bytes-get b2 (max 0 (- p s))) (* 255 gb)))
            (cc (min (bytes-get b2 (max 0 (- (- p s) c))) (* 255 (min ga gb))))]
        (let [(pa (max (- b cc) (- cc b)))
              (pb (max (- a cc) (- cc a)))
              (pc (max (- (+ a b) (* 2 cc)) (- (* 2 cc) (+ a b))))]
          (let [(sa (min (max 0 (min 1 (+ (- pb pa) 1))) (max 0 (min 1 (+ (- pc pa) 1)))))
                (lbc (max 0 (min 1 (+ (- pc pb) 1))))]
            (let [(sb (min (- 1 sa) lbc))]
              (let [(px (+ (min a (* 255 sa)) (+ (min b (* 255 sb)) (min cc (* 255 (- (- 1 sa) sb))))))
                    (e1 (max 0 (- 1 (max (- t 1) (- 1 t)))))
                    (e2 (max 0 (- 1 (max (- t 2) (- 2 t)))))
                    (e3 (max 0 (- 1 (max (- t 3) (- 3 t)))))
                    (e4 (max 0 (- 1 (max (- t 4) (- 4 t)))))]
                (let [(v (pngf.recon-v fb
                           (+ (min a (* 255 e1))
                              (+ (min b (* 255 e2))
                                 (+ (min (pngf.avg-v a b) (* 255 e3))
                                    (min px (* 255 e4)))))))]
                  (bytes-set b2 (+ o i) v))))))))))
