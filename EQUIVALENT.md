# Equivalent mutants of the image library

IMAGE-LIB-1, Part D of
[image-library-proposal.md](https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md). Each row is a
mutant of a **covered** function (verified, with an exact post) that the
verifier also verifies. Under a proved determinacy VC such a mutant computes
the same result as the original on every input of the `pre` domain, or the
verifier is unsound. Each row says why the mutant is equivalent.

`tools/mutants.py` (and `build.sh --mutants`) reads the table below: a
`verified` mutant of a covered function that is not listed here, by function
and printed body, is a soundness alarm and the run exits 1. A row needs a
reason; a row whose reason is empty does not count.

Mutants of shape-verified functions (the pnmhdr scan drivers and `pnm`) are
expected to verify, because their posts do not fix the result, so they are
not listed. Neither are mutants of `blur-at`, which falls back (F1).

Not generated, so not listed: a swap of the two operands of `+` or `*` (the
same term by commutativity), a mutant whose printed body equals the original,
and a duplicate of an earlier mutant of the same function.

| Function | Mutant body | Why it is equivalent |
|---|---|---|
| `geom.clamp-idx` | `(if (<= j 0) 0 (if (> j (- n 1)) (- n 1) j))` | At `j = 0` both bodies give 0 (`(<= j 0)` takes the first branch, `(< j 0)` falls through to `j`, which is 0); every other `j` takes the same branch. |
| `geom.clamp-idx` | `(if (< j 1) 0 (if (> j (- n 1)) (- n 1) j))` | Over the integers `(< j 1)` is `(<= j 0)`: the row above. |
| `geom.clamp-idx` | `(if (< j 0) 0 (if (>= j (- n 1)) (- n 1) j))` | At `j = n - 1` both bodies give `n - 1`; every other `j` takes the same branch. |
| `geom.clamp-idx` | `(if (< j 0) 0 (if (> j (- n 2)) (- n 1) j))` | Over the integers `(> j (- n 2))` is `(>= j (- n 1))`: the row above. |
| `px.clamp-v` | `(if (<= v 0) 0 (if (> v 255) 255 v))` | At `v = 0` both bodies give 0; every other `v` takes the same branch. |
| `px.clamp-v` | `(if (< v 1) 0 (if (> v 255) 255 v))` | Over the integers `(< v 1)` is `(<= v 0)`: the row above. |
| `px.clamp-v` | `(if (< v 0) 0 (if (>= v 255) 255 v))` | At `v = 255` both bodies give 255; every other `v` takes the same branch. |
| `px.clamp-v` | `(if (< v 0) 0 (if (> v 254) 255 v))` | Over the integers `(> v 254)` is `(>= v 255)`: the row above. |
| `pnmhdr.acc-digit` | `(+ (* acc 10) (mod b 48))` | The `pre` has `48 <= b <= 57`, where `b mod 48 = b - 48`. |
| `at-px.gray-at` | `(px.gray-v (bytes-get buf (+ (* 3 i) 1)) (bytes-get buf (* 3 i)) (bytes-get buf (+ (* 3 i) 2)))` | `gray-v` is `(/ (+ r (+ g b)) 3)`, symmetric in its three arguments, and every read is inside the `pre` (`3i + 2 < 3wh`): the swap reads the same three bytes. |
| `at-px.gray-at` | `(px.gray-v (bytes-get buf (+ (* 3 i) 2)) (bytes-get buf (+ (* 3 i) 1)) (bytes-get buf (* 3 i)))` | As the row above. |
| `at-px.gray-at` | `(px.gray-v (bytes-get buf (* 3 i)) (bytes-get buf (+ (* 3 i) 2)) (bytes-get buf (+ (* 3 i) 1)))` | As the row above. |
| `at-flip.hflip-at` | `(let [(y (geom.row-of w c (+ h 1) i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) (xf (geom.hflip-x w x)) (j (geom.offset w h c y xf k))] (bytes-get buf j))` | `row-of`'s result is `(/ i (* w c))`, which does not depend on its `h`; `h` appears only in its `pre` and range, and its `pre` holds with `h + 1` (`i < w h c <= w (h + 1) c`). So `y` is the same. |
| `at-flip.hflip-at` | `(let [(y (geom.row-of c w h i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) (xf (geom.hflip-x w x)) (j (geom.offset w h c y xf k))] (bytes-get buf j))` | `row-of`'s result `(/ i (* w c))`, its `pre` and its range are symmetric in `w` and `c`, so `(geom.row-of c w h i)` is the same value. |
| `at-flip.hflip-at` | `(let [(y (geom.row-of w c h i)) (x (geom.col-of w c (+ h 1) i)) (k (geom.chan-of c i)) (xf (geom.hflip-x w x)) (j (geom.offset w h c y xf k))] (bytes-get buf j))` | As for `row-of` above: `col-of`'s result `(/ (mod i (* w c)) c)` does not depend on its `h`, and its `pre` holds with `h + 1`. |
| `at-flip.vflip-at` | `(let [(y (geom.row-of w c (+ h 1) i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) (yf (geom.vflip-y h y)) (j (geom.offset w h c yf x k))] (bytes-get buf j))` | As for `hflip-at`: `row-of`'s result `(/ i (* w c))` does not depend on its `h`, and its `pre` holds with `h + 1` (`i < w h c <= w (h + 1) c`). So `y` is the same. |
| `at-crop.crop-at` | `(let [(y (geom.row-of cw c (+ ch 1) i)) (x (geom.col-of cw c ch i)) (k (geom.chan-of c i)) (j (geom.offset w h c (+ y0 y) (+ x0 x) k))] (bytes-get buf j))` | `row-of`'s result `(/ i (* cw c))` does not depend on its height argument, and its `pre` holds with `ch + 1` (`i < cw ch c <= cw (ch + 1) c`). So `y` is the same. |
| `at-resize.resize-at` | `(let [(y (geom.row-of dw c (+ dh 1) i)) (x (geom.col-of dw c dh i)) (k (geom.chan-of c i)) (sy (geom.scale-src h dh y)) (sx (geom.scale-src w dw x)) (j (geom.offset w h c sy sx k))] (bytes-get buf j))` | `row-of`'s result `(/ i (* dw c))` does not depend on its height argument, and its `pre` holds with `dh + 1` (`i < dw dh c <= dw (dh + 1) c`). So `y` is the same. |
| `at-flip.hflip-at` | `(let [(y (geom.row-of w c h i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) (xf (geom.hflip-x w x)) (j (geom.offset w (+ h 1) c y xf k))] (bytes-get buf j))` | `offset`'s result `(+ (* (+ (* y w) x) c) k)` does not depend on its `h`; `h` appears only in its `pre` (`y < h`) and range, and the `pre` holds with `h + 1`. So `j` is the same. |
| `at-flip.vflip-at` | `(let [(y (geom.row-of w c h i)) (x (geom.col-of w c (+ h 1) i)) (k (geom.chan-of c i)) (yf (geom.vflip-y h y)) (j (geom.offset w h c yf x k))] (bytes-get buf j))` | `col-of`'s result `(/ (mod i (* w c)) c)` does not depend on its height argument, and its `pre` holds with the height plus 1 (`i < w h c <= w (h + 1) c`). So `x` is the same. |
| `at-flip.vflip-at` | `(let [(y (geom.row-of w c h i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) (yf (geom.vflip-y h y)) (j (geom.offset w (+ h 1) c yf x k))] (bytes-get buf j))` | `offset`'s result `(+ (* (+ (* y w) x) c) k)` does not depend on its `h`; `h` appears only in its `pre` (`y < h`) and range, and the `pre` holds with `h + 1`. So `j` is the same. |
| `at-flip.vflip-at` | `(let [(y (geom.row-of c w h i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) (yf (geom.vflip-y h y)) (j (geom.offset w h c yf x k))] (bytes-get buf j))` | `row-of`'s result `(/ i (* w c))`, its `pre` and its range are symmetric in its first two arguments, so swapping them gives the same `y`. |
| `at-crop.crop-at` | `(let [(y (geom.row-of cw c ch i)) (x (geom.col-of cw c (+ ch 1) i)) (k (geom.chan-of c i)) (j (geom.offset w h c (+ y0 y) (+ x0 x) k))] (bytes-get buf j))` | `col-of`'s result `(/ (mod i (* w c)) c)` does not depend on its height argument, and its `pre` holds with the height plus 1 (`i < w h c <= w (h + 1) c`). So `x` is the same. |
| `at-crop.crop-at` | `(let [(y (geom.row-of c cw ch i)) (x (geom.col-of cw c ch i)) (k (geom.chan-of c i)) (j (geom.offset w h c (+ y0 y) (+ x0 x) k))] (bytes-get buf j))` | `row-of`'s result `(/ i (* w c))`, its `pre` and its range are symmetric in its first two arguments, so swapping them gives the same `y`. |
| `at-crop.crop-at` | `(let [(y (geom.row-of cw c ch i)) (x (geom.col-of cw c ch i)) (k (geom.chan-of c i)) (j (geom.offset w (+ h 1) c (+ y0 y) (+ x0 x) k))] (bytes-get buf j))` | `offset`'s result `(+ (* (+ (* y w) x) c) k)` does not depend on its `h`; `h` appears only in its `pre` and range, and its `pre` holds with `h + 1` (`y0 + y < h < h + 1`). So `j` is the same. Found by the step 6 adversary's `--full` run. |
| `at-resize.resize-at` | `(let [(y (geom.row-of dw c dh i)) (x (geom.col-of dw c (+ dh 1) i)) (k (geom.chan-of c i)) (sy (geom.scale-src h dh y)) (sx (geom.scale-src w dw x)) (j (geom.offset w h c sy sx k))] (bytes-get buf j))` | `col-of`'s result `(/ (mod i (* w c)) c)` does not depend on its height argument, and its `pre` holds with the height plus 1 (`i < w h c <= w (h + 1) c`). So `x` is the same. |
| `at-resize.resize-at` | `(let [(y (geom.row-of dw c dh i)) (x (geom.col-of dw c dh i)) (k (geom.chan-of c i)) (sy (geom.scale-src h dh y)) (sx (geom.scale-src w dw x)) (j (geom.offset w (+ h 1) c sy sx k))] (bytes-get buf j))` | `offset`'s result `(+ (* (+ (* y w) x) c) k)` does not depend on its `h`; `h` appears only in its `pre` (`y < h`) and range, and the `pre` holds with `h + 1`. So `j` is the same. |
| `at-resize.resize-at` | `(let [(y (geom.row-of c dw dh i)) (x (geom.col-of dw c dh i)) (k (geom.chan-of c i)) (sy (geom.scale-src h dh y)) (sx (geom.scale-src w dw x)) (j (geom.offset w h c sy sx k))] (bytes-get buf j))` | `row-of`'s result `(/ i (* w c))`, its `pre` and its range are symmetric in its first two arguments, so swapping them gives the same `y`. |
| `y4m.size-code` | `(if (> fs 268435456) -8 (if (<= (mod (- len start) (+ fs 6)) 0) start -9))` | The `pre` has `start <= len` and `fs >= 3`, so `(mod (- len start) (+ fs 6))` has a nonnegative dividend and a divisor of at least 9; it lies in `[0, fs + 5]`, where `(<= m 0)` holds exactly when `(= m 0)`. Found by the step 5 adversary's `--full` run. |
| `at-pngf.up-at` | `(if (= (mod i (+ s 1)) 0) 2 (if (< i (+ s 2)) (if (and (>= (- (- i (/ i (+ s 1))) 1) 0) (< (- (- i (/ i (+ s 1))) 1) (bytes-length buf))) (bytes-get buf (- (- i (/ i (+ s 1))) 1)) 0) (if (and (>= (- (- (- i (/ i (+ s 1))) 1) s) 0) (< (- (- i (/ i (+ s 1))) 1) (bytes-length buf))) (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) 256) 256) 0)))` | `(< i (+ s 2))` differs from `(< i (+ s 1))` only at `i = s + 1`, where `(mod i (+ s 1))` is 0, so the first branch returns the type byte 2 in both bodies before the comparison is reached. Every other `i` of the `pre` takes the same branch. |
| `at-avg.avg-at` | `(if (= (mod i (+ s 1)) 0) 3 (if (< i (+ s 2)) (if (<= (mod i (+ s 1)) c) (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (/ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) 2)) 256) 256)) (if (<= (mod i (+ s 1)) c) (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (/ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) 2)) 256) 256) (at-avgk.avg-k buf s c (- (- i (/ i (+ s 1))) 1)))))` | `(< i (+ s 2))` differs from `(< i (+ s 1))` only at `i = s + 1`, where `(mod i (+ s 1))` is 0, so the first branch returns the type byte 3 in both bodies before the comparison is reached. Every other `i` of the `pre` takes the same branch. |
