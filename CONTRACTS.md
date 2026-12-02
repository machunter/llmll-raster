# IMAGE-LIB-1 contracts

The contract of every library function, copied from the approved plan
(IMAGE-LIB-1, "Contract plan") and from `docs/design/image-library-proposal.md`
Rev 4b, Part A. These clauses are normative. A source clause may not be
weakened, reordered or reworded to make it verify.

`tools/contracts.py` checks every module that has a section here, through
the compiler's parse (`llmll build M.llmll --emit`, JSON-AST): each `def` in
the source must have an entry, each entry must have a `def`, and each `pre`
and `post` must equal the source clause after whitespace normalisation. `none`
means the function has no such clause. Each entry also records the
signature as declared (parameter names, order, types and return type), which
must equal the source's (plan amendment 2026-12-01: a `bytes[n]` parameter is
a length pre, so retyping one must show here). Every parameter and return type
must be builtin (`int`, `bool`, `bytes`, `bytes[n]`) or a type of the module
written here verbatim; no alias or import is followed.

Format: one `## <module>` section per module, optional ``- type: `(type Name
...)` `` lines before its first entry, one `### <function>` entry per
function, and one `- pre:`, one `- post:` and one `- sig:` line per entry,
each holding its text in backticks (``- sig: `[p: T ...] -> R` ``).

## px

Level L0. Point kernels on one 8-bit sample.

### invert-v
- pre: `(and (>= v 0) (<= v 255))`
- post: `(= result (- 255 v))`
- sig: `[v: int] -> int`

### threshold-v
- pre: `(and (>= v 0) (and (<= v 255) (and (>= t 0) (<= t 255))))`
- post: `(or (and (>= v t) (= result 255)) (and (< v t) (= result 0)))`
- sig: `[v: int t: int] -> int`

### gray-v
- pre: `(and (>= r 0) (and (<= r 255) (and (>= g 0) (and (<= g 255) (and (>= b 0) (<= b 255))))))`
- post: `(= result (/ (+ r (+ g b)) 3))`
- sig: `[r: int g: int b: int] -> int`

### clamp-v
- pre: none
- post: `(and (= result (max 0 (min v 255))) (and (>= result 0) (<= result 255)))`
- sig: `[v: int] -> int`

## geom

Level L0. Index arithmetic. Each post is an equation plus a range (P7). The
six functions shared with `scripts/tests/fixtures/div_var_1/geom.llmll` keep
its clauses, except that `hflip-x` gains its range conjunct.

### offset
- pre: `(and (>= w 1) (and (>= h 1) (and (>= c 1) (and (>= y 0) (and (< y h) (and (>= x 0) (and (< x w) (and (>= k 0) (< k c)))))))))`
- post: `(and (= result (+ (* (+ (* y w) x) c) k)) (and (>= result 0) (< result (* (* w h) c))))`
- sig: `[w: int h: int c: int y: int x: int k: int] -> int`

### row-of
- pre: `(and (>= w 1) (and (>= c 1) (and (>= h 1) (and (>= i 0) (< i (* (* w h) c))))))`
- post: `(and (= result (/ i (* w c))) (and (>= result 0) (< result h)))`
- sig: `[w: int c: int h: int i: int] -> int`

### col-of
- pre: `(and (>= w 1) (and (>= c 1) (and (>= h 1) (and (>= i 0) (< i (* (* w h) c))))))`
- post: `(and (= result (/ (mod i (* w c)) c)) (and (>= result 0) (< result w)))`
- sig: `[w: int c: int h: int i: int] -> int`

### chan-of
- pre: `(and (>= c 1) (>= i 0))`
- post: `(and (= result (mod i c)) (and (>= result 0) (< result c)))`
- sig: `[c: int i: int] -> int`

### hflip-x
- pre: `(and (>= w 1) (and (>= x 0) (< x w)))`
- post: `(and (= result (- (- w 1) x)) (and (>= result 0) (< result w)))`
- sig: `[w: int x: int] -> int`

### vflip-y
- pre: `(and (>= h 1) (and (>= y 0) (< y h)))`
- post: `(and (= result (- (- h 1) y)) (and (>= result 0) (< result h)))`
- sig: `[h: int y: int] -> int`

### clamp-idx
- pre: `(>= n 1)`
- post: `(and (= result (max 0 (min j (- n 1)))) (and (>= result 0) (< result n)))`
- sig: `[n: int j: int] -> int`

### scale-src
- pre: `(and (>= sw 1) (and (>= dw 1) (and (>= x 0) (< x dw))))`
- post: `(and (= result (/ (* x sw) dw)) (and (>= result 0) (< result sw)))`
- sig: `[sw: int dw: int x: int] -> int`

## at-px

Level L1. Per-index generators. Each post restates the source index from
`i` (stride `(* w c)`) and calls nothing. The generators are split over five
modules (`at-px`, `at-flip`, `at-crop`, `at-resize`, `at-blur`) so that each
verifies within the default solver limits (plan amendment 2026-11-30).

### invert-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (- 255 (bytes-get buf i)))`
- sig: `[buf: bytes w: int h: int c: int i: int] -> int`

### threshold-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (and (>= t 0) (<= t 255)) (and (>= i 0) (< i (bytes-length buf)))))`
- post: `(or (and (>= (bytes-get buf i) t) (= result 255)) (and (< (bytes-get buf i) t) (= result 0)))`
- sig: `[buf: bytes w: int h: int c: int t: int i: int] -> int`

### gray-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (= c 3) (and (>= i 0) (< i (* w h)))))`
- post: `(= result (/ (+ (bytes-get buf (* 3 i)) (+ (bytes-get buf (+ (* 3 i) 1)) (bytes-get buf (+ (* 3 i) 2)))) 3))`
- sig: `[buf: bytes w: int h: int c: int i: int] -> int`

## at-flip

Level L1. Per-index generators, as in `at-px`.

### hflip-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (/ i (* w c)) w) (- (- w 1) (/ (mod i (* w c)) c))) c) (mod i c))))`
- sig: `[buf: bytes w: int h: int c: int i: int] -> int`

### vflip-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (- (- h 1) (/ i (* w c))) w) (/ (mod i (* w c)) c)) c) (mod i c))))`
- sig: `[buf: bytes w: int h: int c: int i: int] -> int`

## at-crop

Level L1. Per-index generators, as in `at-px`.

### crop-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= x0 0) (and (>= y0 0) (and (>= cw 1) (and (>= ch 1) (and (<= (+ x0 cw) w) (and (<= (+ y0 ch) h) (and (>= i 0) (< i (* (* cw ch) c))))))))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (+ y0 (/ i (* cw c))) w) (+ x0 (/ (mod i (* cw c)) c))) c) (mod i c))))`
- sig: `[buf: bytes w: int h: int c: int x0: int y0: int cw: int ch: int i: int] -> int`

## at-resize

Level L1. Per-index generators, as in `at-px`.

### resize-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= dw 1) (and (>= dh 1) (and (<= (* (* dw dh) c) 268435456) (and (>= i 0) (< i (* (* dw dh) c)))))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (/ (* (/ i (* dw c)) h) dh) w) (/ (* (/ (mod i (* dw c)) c) w) dw)) c) (mod i c))))`
- sig: `[buf: bytes w: int h: int c: int dw: int dh: int i: int] -> int`

## at-blur

Level L1. Per-index generators, as in `at-px`.

`blur-at` is exempt from the covered target (F1 exemption list, user
decision 2026-11-30): its exact nine-read post stays, but the product check
refuses it, so the body falls back and the function is `uncovered`.

### blur-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (/ (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) -1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) -1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) -1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 0) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) -1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 0) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) -1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 0) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 0) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 0) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) -1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 0) (- w 1)))) c) (mod i c))) (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 1) (- w 1)))) c) (mod i c))))))))))) 9))`
- sig: `[buf: bytes w: int h: int c: int i: int] -> int`

## ops

Level L2. Whole-image operations. Each body is one `bytes-tabulate` over an
imported `at-*` generator, and each post states the length only, so every
`ops` function is shape-verified (Part D): byte `i` of the result is the
generator's value at `i`, which the generator's exact post states.
`props.llmll` tests the whole-image statements (`llmll test`).

`ops.blur` (`[buf w h c]`, pre RASTER, post
`(= (bytes-length result) (bytes-length buf))`) is not in this release. Its
generator `at-blur.blur-at` is not body-faithful (F1 exemption), so a `def`
cannot call it (`core-membership-violation`), and step 4 stops BLOCKED for
`ops.blur` only (plan amendment 2026-11-30).

### invert
- pre: `(and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c))))))`
- post: `(= (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes w: int h: int c: int] -> bytes`

### threshold
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= t 0) (<= t 255)))`
- post: `(= (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes w: int h: int c: int t: int] -> bytes`

### grayscale
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (= c 3))`
- post: `(= (bytes-length result) (* w h))`
- sig: `[buf: bytes w: int h: int c: int] -> bytes`

### hflip
- pre: `(and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c))))))`
- post: `(= (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes w: int h: int c: int] -> bytes`

### vflip
- pre: `(and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c))))))`
- post: `(= (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes w: int h: int c: int] -> bytes`

### crop
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= x0 0) (and (>= y0 0) (and (>= cw 1) (and (>= ch 1) (and (<= (+ x0 cw) w) (<= (+ y0 ch) h)))))))`
- post: `(= (bytes-length result) (* (* cw ch) c))`
- sig: `[buf: bytes w: int h: int c: int x0: int y0: int cw: int ch: int] -> bytes`

### resize
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= dw 1) (and (>= dh 1) (<= (* (* dw dh) c) 268435456))))`
- post: `(= (bytes-length result) (* (* dw dh) c))`
- sig: `[buf: bytes w: int h: int c: int dw: int dh: int] -> bytes`
