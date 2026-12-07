(if (>= i (bytes-length buf)) false (is-three buf i))
(def-shell is-three [buf: bytes j: int] -> bool (pre (and (>= j 0) (< j (bytes-length buf)))) (post (= result (= (bytes-get buf j) 3))) ?is-three-body)
