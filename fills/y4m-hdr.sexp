;; The bodies of holed/y4m-hdr.llmll, filled through llmll checkout, patch and
;; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.

;; ?is-digit-body
(and (>= b 48) (<= b 57))

;; ?acc-digit-body
(+ (* acc 10) (- b 48))

;; ?magic-byte-body
(if (= i 0) 89 (if (= i 1) 85 (if (= i 2) 86 (if (= i 3) 52 (if (= i 4) 77 (if (= i 5) 80 (if (= i 6) 69 (if (= i 7) 71 (if (= i 8) 50 32)))))))))

;; ?marker-byte-body
(if (= i 0) 70 (if (= i 1) 82 (if (= i 2) 65 (if (= i 3) 77 (if (= i 4) 69 10)))))

;; ?is-420-body
(and (= b1 52) (and (= b2 50) (= b3 48)))

;; ?frame-size-body
(+ (* w h) (* 2 (* (/ (+ w 1) 2) (/ (+ h 1) 2))))

;; ?find-lf-body
(if (>= i (bytes-length buf)) -1 (if (= (bytes-get buf i) 10) i (find-lf buf (+ i 1))))

;; ?magic-ok-body
(if (>= i 10) true (if (>= i (bytes-length buf)) false (if (= (bytes-get buf i) (magic-byte i)) (magic-ok buf (+ i 1)) false)))

;; ?marker-ok-body
(if (>= i 6) true (if (>= (+ pos i) (bytes-length buf)) false (if (= (bytes-get buf (+ pos i)) (marker-byte i)) (marker-ok buf pos (+ i 1)) false)))

;; ?find-param-body
(if (>= (+ pos 1) end)
  -1
  (if (= (bytes-get buf pos) 32)
    (if (= (bytes-get buf (+ pos 1)) tag)
      (+ pos 2)
      (find-param buf (+ pos 1) end tag))
    (find-param buf (+ pos 1) end tag)))

;; ?num-end-body
(if (>= pos (bytes-length buf))
  pos
  (let [[b (bytes-get buf pos)]]
    (if (and (>= b 0) (<= b 255))
      (if (is-digit b)
        (if (>= k 9)
          -1
          (num-end buf (+ pos 1) (+ k 1)))
        pos)
      -1)))

;; ?num-val-body
(if (or (< start 0) (> end (bytes-length buf))) 0 (let [(a0 0)] (let [(b0 (bytes-get buf (+ start 0)))] (if (and (>= b0 48) (<= b0 57)) (let [(a1 (+ (* a0 10) (- b0 48)))] (if (>= (+ start 1) end) a1 (let [(b1 (bytes-get buf (+ start 1)))] (if (and (>= b1 48) (<= b1 57)) (let [(a2 (+ (* a1 10) (- b1 48)))] (if (>= (+ start 2) end) a2 (let [(b2 (bytes-get buf (+ start 2)))] (if (and (>= b2 48) (<= b2 57)) (let [(a3 (+ (* a2 10) (- b2 48)))] (if (>= (+ start 3) end) a3 (let [(b3 (bytes-get buf (+ start 3)))] (if (and (>= b3 48) (<= b3 57)) (let [(a4 (+ (* a3 10) (- b3 48)))] (if (>= (+ start 4) end) a4 (let [(b4 (bytes-get buf (+ start 4)))] (if (and (>= b4 48) (<= b4 57)) (let [(a5 (+ (* a4 10) (- b4 48)))] (if (>= (+ start 5) end) a5 (let [(b5 (bytes-get buf (+ start 5)))] (if (and (>= b5 48) (<= b5 57)) (let [(a6 (+ (* a5 10) (- b5 48)))] (if (>= (+ start 6) end) a6 (let [(b6 (bytes-get buf (+ start 6)))] (if (and (>= b6 48) (<= b6 57)) (let [(a7 (+ (* a6 10) (- b6 48)))] (if (>= (+ start 7) end) a7 (let [(b7 (bytes-get buf (+ start 7)))] (if (and (>= b7 48) (<= b7 57)) (let [(a8 (+ (* a7 10) (- b7 48)))] (if (>= (+ start 8) end) a8 (let [(b8 (bytes-get buf (+ start 8)))] (if (and (>= b8 48) (<= b8 57)) (let [(a9 (+ (* a8 10) (- b8 48)))] a9) 0)))) 0)))) 0)))) 0)))) 0)))) 0)))) 0)))) 0)))) 0))))

;; ?field-body
(let [(e (num-end buf pos 0))]
  (if (= e -1) -3
    (if (<= e pos) -2
      (if (> e end) -2
        (if (= e end)
          (if (= t 32) (num-val buf pos e) -2)
          (if (= (bytes-get buf e) t) (num-val buf pos e) -2))))))
