;; The bodies of holed/y4m.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?y4m-w-body
(if (not (y4m-hdr.magic-ok buf 0))
  -1
  (if (< (bytes-length buf) 10)
    -1
    (let [(lf (y4m-hdr.find-lf buf 10))]
      (if (< lf 10)
        -2
        (if (>= lf (bytes-length buf))
          -2
          (let [(p (y4m-hdr.find-param buf 9 lf 87))]
            (if (< p 0)
              -4
              (if (> p lf)
                -4
                (let [(v (y4m-hdr.field buf p lf 32))]
                  (if (< v 0)
                    v
                    (if (= v 0) -5 v)))))))))))

;; ?y4m-h-body
(if (y4m-hdr.magic-ok buf 0)
  (let [(lf (y4m-hdr.find-lf buf 10))]
    (if (< lf 0) -2
      (let [(p (y4m-hdr.find-param buf 9 lf 72))]
        (if (< p 0) -4
          (let [(v (y4m-hdr.field buf p lf 32))]
            (if (< v 0) v (if (= v 0) -5 v)))))))
  -1)

;; ?y4m-fn-body
(if (not (y4m-hdr.magic-ok buf 0))
  -1
  (let [(lf (y4m-hdr.find-lf buf 10))]
    (if (= lf -1)
      -2
      (let [(p (y4m-hdr.find-param buf 9 lf 70))]
        (if (= p -1)
          -6
          (let [(v (y4m-hdr.field buf p lf 58))]
            (if (< v 1) -6 v)))))))

;; ?y4m-fd-body
(if (y4m-hdr.magic-ok buf 0)
  (let [(lf (y4m-hdr.find-lf buf 10))]
    (if (= lf -1)
      -2
      (let [(p (y4m-hdr.find-param buf 9 lf 70))]
        (if (= p -1)
          -6
          (let [(e (y4m-hdr.num-end buf p 0))]
            (if (and (< p e) (< e lf))
              (if (= (bytes-get buf e) 58)
                (let [(v (y4m-hdr.field buf (+ e 1) lf 32))]
                  (if (< v 1) -6 v))
                -6)
              -6))))))
  -1)

;; ?header-end-body refine
(if (not (y4m-hdr.magic-ok buf 0))
  -1
  (let [(lf (y4m-hdr.find-lf buf 10))]
    (if (< lf 0)
      -2
      (let [(w (y4m-w buf))]
        (if (< w 0)
          w
          (let [(h (y4m-h buf))]
            (if (< h 0)
              h
              (let [(rn (y4m-fn buf))]
                (if (< rn 0)
                  rn
                  (let [(rd (y4m-fd buf))]
                    (if (< rd 0)
                      rd
                      (let [(p (y4m-hdr.find-param buf 9 lf 67))]
                        (let [(cbad (if (< p 0)
                                      false
                                      (let [(b1 (hdr-byte buf p lf))
                                            (b2 (hdr-byte buf (+ p 1) lf))
                                            (b3 (hdr-byte buf (+ p 2) lf))
                                            (b4 (hdr-byte buf (+ p 3) lf))
                                            (b5 (hdr-byte buf (+ p 4) lf))]
                                        (or (not (y4m-hdr.is-420 b1 b2 b3))
                                            (and (= b4 112) (and (>= b5 48) (<= b5 57)))))))]
                          (if cbad
                            -7
                            (size-code (bytes-length buf) (+ lf 1) (y4m-hdr.frame-size w h))))))))))))))))
;; spawn
(def-shell hdr-byte [buf: bytes i: int lim: int] -> int
  (pre (and (>= i 0) (<= lim (bytes-length buf))))
  (post (and (=> (< i lim) (= result (bytes-get buf i))) (=> (>= i lim) (= result -1))))
  ?hdr-byte-body)
;; spawn
(def-shell size-code [len: int start: int fs: int] -> int
  (pre (and (>= fs 3) (and (>= start 1) (<= start len))))
  (post (and (=> (> fs 268435456) (= result -8))
             (and (=> (and (<= fs 268435456) (= (mod (- len start) (+ fs 6)) 0)) (= result start))
                  (=> (and (<= fs 268435456) (not (= (mod (- len start) (+ fs 6)) 0))) (= result -9)))))
  ?size-code-body)
;; ?hdr-byte-body
(if (< i lim) (bytes-get buf i) -1)
;; ?size-code-body
(if (> fs 268435456) -8 (if (= (mod (- len start) (+ fs 6)) 0) start -9))

;; ?frame-count-body
(let [(he (header-end buf))]
  (if (< he 0) he
    (let [(w (y4m-w buf)) (h (y4m-h buf))]
      (if (< w 1) -4
        (if (< h 1) -4
          (let [(fs (y4m-hdr.frame-size w h))]
            (/ (- (bytes-length buf) he) (+ fs 6))))))))

;; ?frame-start-body
(let [(he (header-end buf))]
  (if (< he 0) he
    (let [(fc (frame-count buf))]
      (if (or (< k 0) (>= k fc)) -10
        (let [(w (y4m-w buf))]
          (if (< w 1) -10
            (let [(h (y4m-h buf))]
              (if (< h 1) -10
                (let [(fs (y4m-hdr.frame-size w h))]
                  (let [(pos (+ he (* k (+ fs 6))))]
                    (if (or (< pos 0) (> pos (bytes-length buf))) -11
                      (if (y4m-hdr.marker-ok buf pos 0) (+ pos 6) -11))))))))))))

;; ?frame-body
(let [[s (frame-start buf k)] [w (y4m-w buf)] [h (y4m-h buf)]]
  (if (or (< s 0) (or (< w 1) (< h 1)))
    (bytes-slice buf 0 0)
    (let [[fs (y4m-hdr.frame-size w h)]]
      (if (and (>= s 0) (<= (+ s fs) (bytes-length buf)))
        (bytes-slice buf s (+ s fs))
        (bytes-slice buf 0 0)))))

;; ?luma-body
(let [(s (frame-start buf k)) (w (y4m-w buf)) (h (y4m-h buf))]
  (if (and (>= s 0) (and (>= w 1) (and (>= h 1) (<= (+ s (* w h)) (bytes-length buf)))))
    (bytes-slice buf s (+ s (* w h)))
    (bytes-slice buf 0 0)))

;; ?dec-body refine
(let [[k (if (< n 10) 1 (if (< n 100) 2 (if (< n 1000) 3 (if (< n 10000) 4 (if (< n 100000) 5 (if (< n 1000000) 6 (if (< n 10000000) 7 (if (< n 100000000) 8 9))))))))]
      [buf (bytes-widen (dec-digits9 n))]]
  (bytes-slice buf (- 9 k) 9))
;; spawn
(def-shell dec-digits9 [n: int] -> bytes[9]
  (pre (and (>= n 0) (<= n 999999999)))
  (post (= (bytes-length result) 9))
  ?dec-digits9-body)
;; ?dec-digits9-body refine
(let [[z (dec-zero9 n)]
      [b0 (bytes-set z 8 (+ 48 (mod n 10)))]
      [b1 (bytes-set b0 7 (+ 48 (mod (/ n 10) 10)))]
      [b2 (bytes-set b1 6 (+ 48 (mod (/ n 100) 10)))]
      [b3 (bytes-set b2 5 (+ 48 (mod (/ n 1000) 10)))]
      [b4 (bytes-set b3 4 (+ 48 (mod (/ n 10000) 10)))]
      [b5 (bytes-set b4 3 (+ 48 (mod (/ n 100000) 10)))]
      [b6 (bytes-set b5 2 (+ 48 (mod (/ n 1000000) 10)))]
      [b7 (bytes-set b6 1 (+ 48 (mod (/ n 10000000) 10)))]]
  (bytes-set b7 0 (+ 48 (mod (/ n 100000000) 10))))
;; spawn
(def-shell dec-zero9 [n: int] -> bytes[9]
  (pre (and (>= n 0) (<= n 999999999)))
  (post (= (bytes-length result) 9))
  ?dec-zero9-body)
;; ?dec-zero9-body
(bytes-zero)

;; ?frames-out-body refine
(if (>= pos (bytes-length buf))
  (bytes-make 0 0)
  (let [(m (bytes-set (bytes-set (bytes-set (bytes-set (bytes-set (bytes-set (bytes-make 6 10) 0 70) 1 82) 2 65) 3 77) 4 69) 5 10))]
    (frames-tree buf fs m pos (bytes-length buf) (+ 1 (/ (- (- (bytes-length buf) pos) 1) fs)))))
;; spawn
(def-shell frames-tree [buf: bytes fs: int m: bytes lo: int hi: int n: int] -> bytes
  (pre (and (and (= (bytes-length m) 6) (and (= (bytes-get m 0) 70) (and (= (bytes-get m 1) 82) (and (= (bytes-get m 2) 65) (and (= (bytes-get m 3) 77) (and (= (bytes-get m 4) 69) (= (bytes-get m 5) 10))))))) (and (>= fs 1) (and (>= lo 0) (and (<= hi (bytes-length buf)) (and (>= n 1) (and (< (* (- n 1) fs) (- hi lo)) (<= (- hi lo) (* n fs)))))))))
  (post (= (bytes-length result) (+ (- hi lo) (* 6 n))))
  (decreases n)
  ?frames-tree-body)
;; ?frames-tree-body
(if (<= n 1)
  (bytes-concat m (bytes-slice buf lo hi))
  (let [(k (/ n 2))]
    (let [(mid (+ lo (* k fs)))]
      (bytes-concat (frames-tree buf fs m lo mid k) (frames-tree buf fs m mid hi (- n k))))))

;; ?encode-body
(bytes-concat
  (bytes-concat
    (bytes-concat
      (bytes-concat (bytes-from-string "YUV4MPEG2 W") (dec w))
      (bytes-concat (bytes-from-string " H") (dec h)))
    (bytes-concat
      (bytes-concat (bytes-from-string " F") (dec rn))
      (bytes-concat (bytes-concat (bytes-from-string ":") (dec rd)) (bytes-make 1 10))))
  (frames-out buf (y4m-hdr.frame-size w h) 0))
