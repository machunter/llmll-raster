;; The bodies of holed/pngunf.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?unfilter-body refine
(unf-fit (unf-chain f s h c (bytes-make s 0) 0 1) s h)
;; spawn
(def-shell unf-fit [out: bytes s: int h: int] -> bytes
  (post (and (or (= (bytes-length result) 0) (= (bytes-length result) (* s h))) (=> (= (bytes-length out) (* s h)) (= (bytes-length result) (* s h)))))
  ?unf-fit-body)
;; spawn
(def-shell unf-chain [f: bytes s: int h: int c: int prev: bytes r: int fo: int] -> bytes
  (pre (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (<= r h) (and (>= fo 1) (and (= fo (+ 1 (* r (+ s 1)))) (and (= (bytes-length prev) s) (=> (and (>= r 1) (and (>= (- fo (+ s 2)) 0) (and (<= fo (bytes-length f)) (= (bytes-get f (- fo (+ s 2))) 0)))) (= (bytes-get prev (- s 1)) (bytes-get f (- fo 2)))))))))))))
  (post (and (=> (>= r h) (= (bytes-length result) 0)) (=> (and (< r h) (and (<= (+ fo s) (bytes-length f)) (<= (bytes-get f (- fo 1)) 4))) (>= (bytes-length result) s))))
  (decreases (- h r))
  ?unf-chain-body)
;; ?unf-fit-body
(if (= (bytes-length out) (* s h)) out (bytes-make 0 0))
;; ?unf-chain-body refine
(if (or (>= r h) (> (+ fo s) (bytes-length f)))
  (bytes-make 0 0)
  (let [(t (bytes-get f (- fo 1)))]
    (if (> t 4)
      (bytes-make 0 0)
      (let [(row (unf-one f s c prev (bytes-make s 0) t fo (- s 1)))]
        (bytes-concat row (unf-chain f s h c row (+ r 1) (+ fo (+ s 1))))))))
;; spawn
(def-shell unf-one [f: bytes s: int c: int prev: bytes buf: bytes t: int fo: int i: int] -> bytes
  (pre (and (>= s 1) (and (or (= c 1) (= c 3)) (and (>= t 0) (and (<= t 4) (and (= (bytes-length buf) s) (and (= (bytes-length prev) s) (and (>= fo 0) (and (<= (+ fo s) (bytes-length f)) (and (>= i (- 0 1)) (< i s)))))))))))
  (post (and (= (bytes-length result) s) (and (=> (and (>= i 0) (= t 0)) (= (bytes-get result i) (bytes-get f (+ fo i)))) (and (=> (and (>= i 0) (and (= t 1) (>= i c))) (= (bytes-get result i) (mod (+ (bytes-get f (+ fo i)) (bytes-get result (- i c))) 256))) (and (=> (and (>= i 0) (and (= t 1) (< i c))) (= (bytes-get result i) (bytes-get f (+ fo i)))) (=> (and (>= i 0) (= t 2)) (= (bytes-get result i) (mod (+ (bytes-get f (+ fo i)) (bytes-get prev i)) 256))))))))
  (decreases (+ i 1))
  ?unf-one-body)
;; ?unf-one-body
(if (< i 0)
  buf
  (let [(b2 (unf-one f s c prev buf t fo (- i 1)))]
    (let [(fb (bytes-get f (+ fo i)))
          (ga (max 0 (min 1 (+ (- i c) 1))))]
      (let [(a (min (bytes-get b2 (max 0 (- i c))) (* 255 ga)))
            (b (bytes-get prev i))
            (cc (min (bytes-get prev (max 0 (- i c))) (* 255 ga)))]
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
                  (bytes-set b2 i v))))))))))
