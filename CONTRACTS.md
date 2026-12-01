# IMAGE-LIB-1 contracts

The contract of every library function, copied from the approved plan
(IMAGE-LIB-1, "Contract plan") and from `docs/design/image-library-proposal.md`
Rev 4b, Part A. These clauses are normative. A source clause may not be
weakened, reordered or reworded to make it verify.

`tools/contracts.py` checks every module that has a section here, through
the compiler's parse (`llmll build M.llmll --emit`, JSON-AST): each `def` in
the source must have an entry, each entry must have a `def`, and each `pre`
and `post` must equal the source clause after whitespace normalisation. `none`
means the function has no such clause. Every parameter and return type must be
builtin (`int`, `bool`, `bytes`, `bytes[n]`) or a type of the module written
here verbatim; no alias or import is followed.

Format: one `## <module>` section per module, optional ``- type: `(type Name
...)` `` lines before its first entry, one `### <function>` entry per
function, and one `- pre:` and one `- post:` line per entry, each holding the
clause in backticks.

## px

Level L0. Point kernels on one 8-bit sample.

### invert-v
- pre: `(and (>= v 0) (<= v 255))`
- post: `(= result (- 255 v))`

### threshold-v
- pre: `(and (>= v 0) (and (<= v 255) (and (>= t 0) (<= t 255))))`
- post: `(or (and (>= v t) (= result 255)) (and (< v t) (= result 0)))`

### gray-v
- pre: `(and (>= r 0) (and (<= r 255) (and (>= g 0) (and (<= g 255) (and (>= b 0) (<= b 255))))))`
- post: `(= result (/ (+ r (+ g b)) 3))`

### clamp-v
- pre: none
- post: `(and (= result (max 0 (min v 255))) (and (>= result 0) (<= result 255)))`

## geom

Level L0. Index arithmetic. Each post is an equation plus a range (P7). The
six functions shared with `scripts/tests/fixtures/div_var_1/geom.llmll` keep
its clauses, except that `hflip-x` gains its range conjunct.

### offset
- pre: `(and (>= w 1) (and (>= h 1) (and (>= c 1) (and (>= y 0) (and (< y h) (and (>= x 0) (and (< x w) (and (>= k 0) (< k c)))))))))`
- post: `(and (= result (+ (* (+ (* y w) x) c) k)) (and (>= result 0) (< result (* (* w h) c))))`

### row-of
- pre: `(and (>= w 1) (and (>= c 1) (and (>= h 1) (and (>= i 0) (< i (* (* w h) c))))))`
- post: `(and (= result (/ i (* w c))) (and (>= result 0) (< result h)))`

### col-of
- pre: `(and (>= w 1) (and (>= c 1) (and (>= h 1) (and (>= i 0) (< i (* (* w h) c))))))`
- post: `(and (= result (/ (mod i (* w c)) c)) (and (>= result 0) (< result w)))`

### chan-of
- pre: `(and (>= c 1) (>= i 0))`
- post: `(and (= result (mod i c)) (and (>= result 0) (< result c)))`

### hflip-x
- pre: `(and (>= w 1) (and (>= x 0) (< x w)))`
- post: `(and (= result (- (- w 1) x)) (and (>= result 0) (< result w)))`

### vflip-y
- pre: `(and (>= h 1) (and (>= y 0) (< y h)))`
- post: `(and (= result (- (- h 1) y)) (and (>= result 0) (< result h)))`

### clamp-idx
- pre: `(>= n 1)`
- post: `(and (= result (max 0 (min j (- n 1)))) (and (>= result 0) (< result n)))`

### scale-src
- pre: `(and (>= sw 1) (and (>= dw 1) (and (>= x 0) (< x dw))))`
- post: `(and (= result (/ (* x sw) dw)) (and (>= result 0) (< result sw)))`

## at-px

Level L1. Per-index generators. Each post restates the source index from
`i` (stride `(* w c)`) and calls nothing. The generators are split over five
modules (`at-px`, `at-flip`, `at-crop`, `at-resize`, `at-blur`) so that each
verifies within the default solver limits (plan amendment 2026-11-30).

### invert-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (- 255 (bytes-get buf i)))`

### threshold-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (and (>= t 0) (<= t 255)) (and (>= i 0) (< i (bytes-length buf)))))`
- post: `(or (and (>= (bytes-get buf i) t) (= result 255)) (and (< (bytes-get buf i) t) (= result 0)))`

### gray-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (= c 3) (and (>= i 0) (< i (* w h)))))`
- post: `(= result (/ (+ (bytes-get buf (* 3 i)) (+ (bytes-get buf (+ (* 3 i) 1)) (bytes-get buf (+ (* 3 i) 2)))) 3))`

## at-flip

Level L1. Per-index generators, as in `at-px`.

### hflip-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (/ i (* w c)) w) (- (- w 1) (/ (mod i (* w c)) c))) c) (mod i c))))`

### vflip-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (- (- h 1) (/ i (* w c))) w) (/ (mod i (* w c)) c)) c) (mod i c))))`

## at-crop

Level L1. Per-index generators, as in `at-px`.

### crop-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= x0 0) (and (>= y0 0) (and (>= cw 1) (and (>= ch 1) (and (<= (+ x0 cw) w) (and (<= (+ y0 ch) h) (and (>= i 0) (< i (* (* cw ch) c))))))))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (+ y0 (/ i (* cw c))) w) (+ x0 (/ (mod i (* cw c)) c))) c) (mod i c))))`

## at-resize

Level L1. Per-index generators, as in `at-px`.

### resize-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= dw 1) (and (>= dh 1) (and (<= (* (* dw dh) c) 268435456) (and (>= i 0) (< i (* (* dw dh) c)))))))`
- post: `(= result (bytes-get buf (+ (* (+ (* (/ (* (/ i (* dw c)) h) dh) w) (/ (* (/ (mod i (* dw c)) c) w) dw)) c) (mod i c))))`

## at-blur

Level L1. Per-index generators, as in `at-px`.

`blur-at` is exempt from the covered target (F1 exemption list, user
decision 2026-11-30): its exact nine-read post stays, but the product check
refuses it, so the body falls back and the function is `uncovered`.

### blur-at
- pre: `(and (and (>= w 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* (* w h) c) 268435456) (= (bytes-length buf) (* (* w h) c)))))) (and (>= i 0) (< i (bytes-length buf))))`
- post: `(= result (/ (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) -1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) -1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) -1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 0) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) -1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 0) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) -1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 0) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 0) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 0) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) -1) (- w 1)))) c) (mod i c))) (+ (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 0) (- w 1)))) c) (mod i c))) (bytes-get buf (+ (* (+ (* (max 0 (min (+ (/ i (* w c)) 1) (- h 1))) w) (max 0 (min (+ (/ (mod i (* w c)) c) 1) (- w 1)))) c) (mod i c))))))))))) 9))`
