;; The bodies of holed/pngunf.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?unfilter-body refine
(unf-rows f s h c (bytes-make (* s h) 0) 0 0 1)
;; spawn
(def-shell unf-rows [f: bytes s: int h: int c: int buf: bytes r: int o: int fo: int] -> bytes
  (pre (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (<= r h) (and (>= o 0) (and (>= fo 1) (and (or (= r 0) (>= o s)) (= (- (bytes-length f) fo) (+ (- (bytes-length buf) o) (- (- h r) 1))))))))))))
  (post (and (or (= (bytes-length result) 0) (= (bytes-length result) (bytes-length buf)))
 (and (=> (or (>= r h) (< (- (bytes-length buf) o) s)) (= (bytes-length result) (bytes-length buf)))
  (and (=> (and (< r h) (and (>= (- (bytes-length buf) o) s) (> (bytes-get f (- fo 1)) 4))) (= (bytes-length result) 0))
       (=> (and (= r (- h 1)) (and (>= (- (bytes-length buf) o) s) (<= (bytes-get f (- fo 1)) 4))) (= (bytes-length result) (bytes-length buf)))))))
  (decreases (- h r))
  ?unf-rows-body)
;; ?unf-rows-body refine
(if (or (>= r h) (< (- (bytes-length buf) o) s)) buf
  (if (> (bytes-get f (- fo 1)) 4) (bytes-make 0 0)
    (unf-rows f s h c (unf-row f s c buf (bytes-get f (- fo 1)) fo o r (- s 1)) (+ r 1) (+ o s) (+ fo (+ s 1)))))
;; spawn
(def-shell unf-row [f: bytes s: int c: int buf: bytes t: int fo: int o: int r: int i: int] -> bytes
  (pre (and (>= s 1) (and (or (= c 1) (= c 3)) (and (>= t 0) (and (<= t 4) (and (>= o 0) (and (<= (+ o s) (bytes-length buf)) (and (>= fo 0) (and (<= (+ fo s) (bytes-length f)) (and (>= r 0) (and (or (= r 0) (>= o s)) (and (>= i (- 0 1)) (< i s)))))))))))))
  (post (and (= (bytes-length result) (bytes-length buf)) (and (=> (and (>= i 0) (= t 0)) (= (bytes-get result (+ o i)) (bytes-get f (+ fo i)))) (and (=> (and (>= i 0) (and (= t 1) (>= i c))) (= (bytes-get result (+ o i)) (mod (+ (bytes-get f (+ fo i)) (bytes-get result (- (+ o i) c))) 256))) (and (=> (and (>= i 0) (and (= t 1) (< i c))) (= (bytes-get result (+ o i)) (bytes-get f (+ fo i)))) (and (=> (and (>= i 0) (and (= t 2) (>= r 1))) (= (bytes-get result (+ o i)) (mod (+ (bytes-get f (+ fo i)) (bytes-get result (- (+ o i) s))) 256))) (=> (and (>= i 0) (and (= t 2) (= r 0))) (= (bytes-get result (+ o i)) (bytes-get f (+ fo i))))))))))
  (decreases (+ i 1))
  ?unf-row-body)
;; ?unf-row-body
(if (< i 0) buf
  (let [(p (unf-row f s c buf t fo o r (- i 1)))
        (x (bytes-get f (+ fo i)))
        (fa (min 1 (max 0 (+ (- i c) 1))))
        (fb (min 1 r))
        (a (min (bytes-get p (max (- (+ o i) c) 0)) (* 255 fa)))
        (b (min (bytes-get p (max (- (+ o i) s) 0)) (* 255 fb)))
        (cc (min (bytes-get p (max (- (- (+ o i) s) c) 0)) (* 255 (min fa fb))))]
    (if (= t 0) (bytes-set p (+ o i) x)
      (if (= t 1) (bytes-set p (+ o i) (pngf.recon-v x a))
        (if (= t 2) (bytes-set p (+ o i) (pngf.recon-v x b))
          (if (= t 3) (bytes-set p (+ o i) (pngf.recon-v x (pngf.avg-v a b)))
            (bytes-set p (+ o i) (pngf.recon-v x (pngf.paeth-v a b cc)))))))))
