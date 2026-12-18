# IMAGE-LIB-1 contracts

The contract of every library function, copied from the approved plan
(IMAGE-LIB-1, "Contract plan") and from the design,
[image-library-proposal.md](https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md) Rev 4b, Part A. These clauses are normative. A source clause may not be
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
six functions shared with `tests/fixtures/div_var_1/geom.llmll` keep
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

## pnmhdr

Level L1. Byte-level PNM header scans (Part A, "Untrusted input"). Bytes are
ints `0..255`. The per-byte kernels `is-digit`, `is-ws` and `acc-digit` have
exact posts and are in the covered target. The scan drivers `skip-ws`,
`num-end` and `num-val` are `def-shell` (they call the kernels of this
module) and shape-verified (F1). `num-end` holds the digit cap (rule 1): it
reads at most ten bytes and gives `-1` at a tenth digit.

The plan gives no `pre` for `skip-ws` and `num-end`. Each takes
`(and (>= pos 0) (<= pos (bytes-length buf)))`, without which its post cannot
hold (a `pos` past the end has no result `>= pos` and `<= (bytes-length
buf)`). `num-val` takes the plan's pre as written, and its body checks the
buffer bounds and the digits itself (a non-digit gives 0).

### is-digit
- pre: `(and (>= b 0) (<= b 255))`
- post: `(= result (and (>= b 48) (<= b 57)))`
- sig: `[b: int] -> bool`

### is-ws
- pre: `(and (>= b 0) (<= b 255))`
- post: `(= result (or (= b 32) (or (= b 9) (or (= b 10) (= b 13)))))`
- sig: `[b: int] -> bool`

### acc-digit
- pre: `(and (>= acc 0) (and (< acc 100000000) (and (>= b 48) (<= b 57))))`
- post: `(= result (+ (* acc 10) (- b 48)))`
- sig: `[acc: int b: int] -> int`

### skip-ws
- pre: `(and (>= pos 0) (<= pos (bytes-length buf)))`
- post: `(and (>= result pos) (<= result (bytes-length buf)))`
- sig: `[buf: bytes pos: int] -> int`

### num-end
- pre: `(and (>= pos 0) (<= pos (bytes-length buf)))`
- post: `(or (= result (- 0 1)) (and (> result pos) (and (<= result (+ pos 9)) (<= result (bytes-length buf)))))`
- sig: `[buf: bytes pos: int] -> int`

### num-val
- pre: `(and (< start end) (<= end (+ start 9)))`
- post: `(and (>= result 0) (< result 1000000000))`
- sig: `[buf: bytes start: int end: int] -> int`

## pnm

Level L2. The PNM codec: P5 (`c = 1`) and P6 (`c = 3`), maxval 255. Every
function is shape-verified (F1). A decode function returns a value or a
negative sentinel: `-1` not P5 or P6, `-2` a malformed header, `-3` a number
of ten or more digits, `-4` a comment, `-5` a width or height of 0, `-6` a
maxval other than 255, `-7` `w·h·c` above the cap 2²⁸, `-8` `w·h·c` other
than the payload size. `header-end` makes the size check (`-7`, `-8`) before
it returns an offset, and `payload` slices only at an offset `header-end`
returned (rules 2 and 3). `pnm-c`, `pnm-w`, `pnm-h` and `pnm-maxval` take no
`pre` (the plan gives none), nor does `payload`.

`encode` takes a `pre` the plan does not give: `w` and `h` in `1..999999999`.
Its body writes each header number from its nine decimal digits with
`bytes-make` and `bytes-concat`, because `int-to-string` is outside the
verified fragment, so a tenth digit would be lost.

### pnm-c
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`

### pnm-w
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`

### pnm-h
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`

### pnm-maxval
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`

### header-end
- pre: none
- post: `(or (< result 0) (and (>= result 1) (<= result (bytes-length buf))))`
- sig: `[buf: bytes] -> int`

### payload
- pre: none
- post: `(<= (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes] -> bytes`

### encode
- pre: `(and (>= w 1) (and (<= w 999999999) (and (>= h 1) (<= h 999999999))))`
- post: `(> (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes w: int h: int c: int] -> bytes`

## y4m-hdr

Level L1 (IMAGE-LIB-2). Byte-level YUV4MPEG2 header scans (Part A,
"Untrusted input"). Bytes are ints `0..255`. The module is built through the
hole workflow: the skeleton is `holed/y4m-hdr.llmll`, the bodies are
`fills/y4m-hdr.sexp`, and `y4m-hdr.llmll` is generated from them by
`tools/holes.py`. The kernels `is-digit`, `acc-digit`, `magic-byte`,
`marker-byte`, `is-420` and `frame-size` have exact posts and are in the
covered target. The scan drivers `find-lf`, `magic-ok`, `marker-ok`,
`find-param`, `num-end`, `num-val` and `field` are `def-shell` (they call the
kernels of this module, or themselves) and shape-verified (F1): an exact post
would need a quantifier over the bytes they scan. `num-end` holds the digit
cap (rule 1). Sources: `examples/y4m` (hdr, raster, ybuf) and `pnmhdr`.
A `- decreases:` line is the skeleton's measure; `tools/contracts.py` does
not read it, and `tools/holes.py refill` keeps the source equal to the
skeleton.

### is-digit
- pre: `(and (>= b 0) (<= b 255))`
- post: `(= result (and (>= b 48) (<= b 57)))`
- sig: `[b: int] -> bool`
- does: True for an ASCII digit `0`..`9` (48..57). From `examples/y4m` hdr `is-digit?`, with the byte `pre` of `pnmhdr.is-digit`.

### acc-digit
- pre: `(and (>= acc 0) (and (< acc 100000000) (and (>= b 48) (<= b 57))))`
- post: `(= result (+ (* acc 10) (- b 48)))`
- sig: `[acc: int b: int] -> int`
- does: One step of a decimal fold: `acc` times 10 plus the digit `b`. As `pnmhdr.acc-digit`; the `pre` bounds `acc` so a ninth digit stays below 10^9.

### magic-byte
- pre: `(and (>= i 0) (<= i 9))`
- post: `(and (=> (= i 0) (= result 89)) (and (=> (= i 1) (= result 85)) (and (=> (= i 2) (= result 86)) (and (=> (= i 3) (= result 52)) (and (=> (= i 4) (= result 77)) (and (=> (= i 5) (= result 80)) (and (=> (= i 6) (= result 69)) (and (=> (= i 7) (= result 71)) (and (=> (= i 8) (= result 50)) (=> (= i 9) (= result 32)))))))))))`
- sig: `[i: int] -> int`
- does: Byte `i` of the 10-byte magic `YUV4MPEG2 ` (the magic and its space). From `examples/y4m` hdr `magic-byte`, with the space added as byte 9.

### marker-byte
- pre: `(and (>= i 0) (<= i 5))`
- post: `(and (=> (= i 0) (= result 70)) (and (=> (= i 1) (= result 82)) (and (=> (= i 2) (= result 65)) (and (=> (= i 3) (= result 77)) (and (=> (= i 4) (= result 69)) (=> (= i 5) (= result 10)))))))`
- sig: `[i: int] -> int`
- does: Byte `i` of the 6-byte frame marker `FRAME` LF. Adapted from `examples/y4m` raster `marker-step`: frame parameters are refused in this release, so the marker is fixed.

### is-420
- pre: none
- post: `(= result (and (= b1 52) (and (= b2 50) (= b3 48))))`
- sig: `[b1: int b2: int b3: int] -> bool`
- does: True when the three bytes after a `C` tag are `420` (52 50 48). An argument is -1 when the value is shorter. From `examples/y4m` hdr `chroma-420?`, renamed.

### frame-size
- pre: `(and (>= w 1) (>= h 1))`
- post: `(and (= result (+ (* w h) (* 2 (* (/ (+ w 1) 2) (/ (+ h 1) 2))))) (>= result 3))`
- sig: `[w: int h: int] -> int`
- does: The bytes of one 4:2:0 frame payload: the `w`x`h` luma plane and two chroma planes of `ceil(w/2)` x `ceil(h/2)`. From `examples/y4m` raster `frame-size`, whose bound post measures not exact (`--determinacy`, llmll 0.45.0); this post is the equation.

### find-lf
- pre: `(and (>= i 0) (<= i (bytes-length buf)))`
- post: `(or (= result -1) (and (>= result i) (< result (bytes-length buf))))`
- sig: `[buf: bytes i: int] -> int`
- decreases: `(- (bytes-length buf) i)`
- does: The offset of the first LF (10) at or after `i`; -1 when there is none. From `examples/y4m` ybuf `find-lf`, unchanged.

### magic-ok
- pre: `(and (>= i 0) (and (<= i 10) (<= i (bytes-length buf))))`
- post: `(=> result (>= (bytes-length buf) 10))`
- sig: `[buf: bytes i: int] -> bool`
- decreases: `(- 10 i)`
- does: True when bytes `i`..9 of `buf` are bytes `i`..9 of the magic (`magic-byte`); false when `buf` ends first or a byte differs. Call it with `i` = 0.

### marker-ok
- pre: `(and (>= pos 0) (and (>= i 0) (and (<= i 6) (<= (+ pos i) (bytes-length buf)))))`
- post: `(=> result (<= (+ pos 6) (bytes-length buf)))`
- sig: `[buf: bytes pos: int i: int] -> bool`
- decreases: `(- 6 i)`
- does: True when bytes `pos+i`..`pos+5` of `buf` are bytes `i`..5 of the frame marker (`marker-byte`); false when `buf` ends first or a byte differs. Call it with `i` = 0.

### find-param
- pre: `(and (>= pos 0) (and (<= pos end) (<= end (bytes-length buf))))`
- post: `(or (= result -1) (and (> result pos) (<= result end)))`
- sig: `[buf: bytes pos: int end: int tag: int] -> int`
- decreases: `(- end pos)`
- does: For the least `j` with `pos <= j`, `j + 1 < end`, byte `j` = 32 (space) and byte `j+1` = `tag`: `j + 2`, the first byte of that parameter's value. -1 when there is no such `j`. The first occurrence wins.

### num-end
- pre: `(and (>= pos 0) (and (<= pos (bytes-length buf)) (and (>= k 0) (<= k 9))))`
- post: `(or (= result -1) (and (>= result pos) (and (<= result (+ pos (- 9 k))) (<= result (bytes-length buf)))))`
- sig: `[buf: bytes pos: int k: int] -> int`
- decreases: `(- 9 k)`
- does: `k` digits are already read. The end (exclusive) of the run of ASCII digits that starts at `pos`: `pos` when byte `pos` is not a digit or `pos` is the end of `buf`; -1 when the run has `10 - k` or more digits (the digit cap, rule 1: at most 9 digits in all). Call it with `k` = 0.

### num-val
- pre: `(and (< start end) (<= end (+ start 9)))`
- post: `(and (>= result 0) (< result 1000000000))`
- sig: `[buf: bytes start: int end: int] -> int`
- does: The decimal value of bytes `start`..`end-1` (at most 9 digits); 0 when `start < 0`, `end > (bytes-length buf)`, or one of them is not a digit. The contract of `pnmhdr.num-val`.

### field
- pre: `(and (>= pos 0) (and (<= pos end) (< end (bytes-length buf))))`
- post: `(or (= result -2) (or (= result -3) (and (>= result 0) (< result 1000000000))))`
- sig: `[buf: bytes pos: int end: int t: int] -> int`
- does: The number that starts at `pos` in a header whose LF is at `end`. Let `e` be `(num-end buf pos 0)`. -3 when `e` = -1 (ten or more digits). -2 when `e` = `pos` (no digit), when `e > end`, when `e` = `end` and `t` is not 32, or when `e < end` and byte `e` is not `t`. Otherwise `(num-val buf pos e)`. So with `t` = 32 a value ends at a space or at the LF; with `t` = 58 it ends at a colon.

## y4m

Level L2 (IMAGE-LIB-2). The Y4M codec: YUV4MPEG2, 4:2:0, 8-bit samples.
Built through the hole workflow (`holed/y4m.llmll`, `fills/y4m.sexp`). Every
function is `def-shell` and shape-verified (F1). A decode function returns a
value or a negative sentinel: `-1` not a YUV4MPEG2 stream (the first 10
bytes are not `YUV4MPEG2 `), `-2` a malformed header (no LF; a `W` or `H`
value with no digit, or followed by a byte other than a space or the LF),
`-3` a `W` or `H` value of ten or more digits, `-4` no `W` or no `H`, `-5` a
width or height of 0, `-6` no `F`, or an `F` that is not `<n>:<d>` with
`n`, `d` in `1..999999999`, `-7` a `C` value that does not start with `420`,
or that starts with `420p` and a digit (samples above 8 bits, as ffmpeg's
`C420p10`), `-8` a frame size above the cap 2^28, `-9` the bytes after the
header are not a whole number of frames, `-10` a frame index out of range, `-11` a
frame marker other than exactly `FRAME` LF. Parameters are separated by
spaces; the first occurrence of a tag wins; `I`, `A`, `X` and unknown
parameters are ignored. A stream with no `C` is 4:2:0 with 8-bit samples
(the YUV4MPEG2 default) even when an `X` parameter says otherwise:
ffmpeg reads `XYSCSS=444` or `XYSCSS=420P10` there, this contract does not.
`header-end` makes the size check (`-8`, `-9`) before it returns an offset, and `frame`, `frame-start` and `luma` give an
offset or slice only after it (rules 2 and 3). `encode` writes the minimal
header (no `C`).

### y4m-w
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`
- does: The width. -1 when `(magic-ok buf 0)` is false; -2 when `(find-lf buf 10)` is -1; else, with `lf` that offset: -4 when `(find-param buf 9 lf 87)` (`W`) is -1; else `v` = `(field buf p lf 32)`: `v` when negative (-2, -3), -5 when 0, else `v`.

### y4m-h
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`
- does: The height: as `y4m-w`, with the tag `H` (72).

### y4m-fn
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`
- does: The frame-rate numerator. -1 and -2 as `y4m-w`; -6 when `(find-param buf 9 lf 70)` (`F`) is -1; else `v` = `(field buf p lf 58)`: -6 when `v < 1`, else `v`.

### y4m-fd
- pre: none
- post: `(or (< result 0) (>= result 1))`
- sig: `[buf: bytes] -> int`
- does: The frame-rate denominator. -1 and -2 as `y4m-w`; -6 when there is no `F`; else `e` = `(num-end buf p 0)`: -6 unless `p < e < lf` and byte `e` is 58 (`:`); else `v` = `(field buf (+ e 1) lf 32)`: -6 when `v < 1`, else `v`.

### header-end
- pre: none
- post: `(or (< result 0) (and (>= result 1) (<= result (bytes-length buf))))`
- sig: `[buf: bytes] -> int`
- does: The offset of the first frame marker, after every header check, in this order: -1 (magic), -2 (no LF), the first negative of `y4m-w`, `y4m-h`, `y4m-fn`, `y4m-fd`; -7 when `(find-param buf 9 lf 67)` (`C`) is `p >= 0` and either `(is-420 b1 b2 b3)` is false, or `b4` is 112 (`p`) and `b5` is a digit (48..57) (a depth above 8 bits: `C420p9` to `C420p16`; `C420paldv` stays 8-bit), where `bj` is byte `p+j-1` when `p+j-1 < lf` and -1 otherwise; then the size check (rule 2) with `fs` = `(frame-size w h)`: -8 when `fs > 268435456`; -9 unless `(bytes-length buf) - (lf + 1)` is a multiple of `fs + 6`; else `lf + 1`. No allocation (rule 3).

### frame-count
- pre: none
- post: `(or (< result 0) (<= result (bytes-length buf)))`
- sig: `[buf: bytes] -> int`
- does: The number of frames, `((bytes-length buf) - he) / (fs + 6)`, or the sentinel of `header-end`.

### frame-start
- pre: none
- post: `(or (< result 0) (and (>= result 1) (<= result (bytes-length buf))))`
- sig: `[buf: bytes k: int] -> int`
- does: The offset of frame `k`'s payload: the sentinel of `header-end` when negative; -10 when `k < 0` or `k >= (frame-count buf)`; with `pos` = `he + k (fs + 6)`: -11 unless `(marker-ok buf pos 0)` (a marker other than exactly `FRAME` LF, including frame parameters); else `pos + 6`.

### frame
- pre: none
- post: `(<= (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes k: int] -> bytes`
- does: Frame `k`'s payload, the `fs` bytes at `(frame-start buf k)`, as a slice; no bytes when `frame-start` gives a sentinel.

### luma
- pre: none
- post: `(<= (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes k: int] -> bytes`
- does: Frame `k`'s Y plane, the first `w h` bytes of its payload, as a slice: an 8-bit raster with `c` = 1. No bytes when `frame-start` gives a sentinel.

### dec
- pre: `(and (>= n 0) (<= n 999999999))`
- post: `(and (>= (bytes-length result) 1) (<= (bytes-length result) 9))`
- sig: `[n: int] -> bytes`
- does: The decimal digits of `n`, without leading zeros (`0` for 0): 1 to 9 bytes.

### frames-out
- pre: `(and (>= fs 1) (and (>= pos 0) (<= pos (bytes-length buf))))`
- post: `(>= (bytes-length result) (- (bytes-length buf) pos))`
- sig: `[buf: bytes fs: int pos: int] -> bytes`
- decreases: `(- (bytes-length buf) pos)`
- does: For each chunk of `fs` bytes of `buf` from `pos`: the marker `FRAME` LF, then the chunk; a last chunk shorter than `fs` is written as it is. No bytes when `pos` is the end of `buf`.

### encode
- pre: `(and (and (>= w 1) (<= w 999999999)) (and (and (>= h 1) (<= h 999999999)) (and (and (>= rn 1) (<= rn 999999999)) (and (>= rd 1) (<= rd 999999999)))))`
- post: `(> (bytes-length result) (bytes-length buf))`
- sig: `[buf: bytes w: int h: int rn: int rd: int] -> bytes`
- does: The header line `YUV4MPEG2 W<w> H<h> F<rn>:<rd>` LF (no `C`: 4:2:0 by default), then `(frames-out buf (frame-size w h) 0)`. `buf` holds whole frame payloads.

## pngf

Level L0 (PNG-FILTER-1). The PNG filter kernels on 8-bit bytes (PNG section 9). Built through the hole workflow (`holed/pngf.llmll`, `fills/pngf.sexp`). Every function has an exact post and is in the covered target. `mod` is only ever applied to a nonnegative dividend.

### paeth-v
- pre: `(and (and (>= a 0) (<= a 255)) (and (and (>= b 0) (<= b 255)) (and (>= c 0) (<= c 255))))`
- post: `(and (=> (and (<= (max (- b c) (- c b)) (max (- a c) (- c a))) (<= (max (- b c) (- c b)) (max (- (+ a b) (* 2 c)) (- (* 2 c) (+ a b))))) (= result a)) (and (=> (and (not (and (<= (max (- b c) (- c b)) (max (- a c) (- c a))) (<= (max (- b c) (- c b)) (max (- (+ a b) (* 2 c)) (- (* 2 c) (+ a b)))))) (<= (max (- a c) (- c a)) (max (- (+ a b) (* 2 c)) (- (* 2 c) (+ a b))))) (= result b)) (=> (and (not (and (<= (max (- b c) (- c b)) (max (- a c) (- c a))) (<= (max (- b c) (- c b)) (max (- (+ a b) (* 2 c)) (- (* 2 c) (+ a b)))))) (> (max (- a c) (- c a)) (max (- (+ a b) (* 2 c)) (- (* 2 c) (+ a b))))) (= result c))))`
- sig: `[a: int b: int c: int] -> int`
- does: The Paeth predictor (PNG section 9.4): the one of `a` (left), `b` (above), `c` (above left) nearest `p = a + b - c`, ties to `a`, then `b`. `|p - a| = |b - c|`, `|p - b| = |a - c|`, `|p - c| = |a + b - 2c|`.

### avg-v
- pre: `(and (and (>= a 0) (<= a 255)) (and (>= b 0) (<= b 255)))`
- post: `(and (= result (/ (+ a b) 2)) (and (>= result 0) (<= result 255)))`
- sig: `[a: int b: int] -> int`
- does: The Average predictor: `(a + b) / 2`, rounded down.

### filt-v
- pre: `(and (and (>= x 0) (<= x 255)) (and (>= p 0) (<= p 255)))`
- post: `(and (= result (mod (+ (- x p) 256) 256)) (and (>= result 0) (<= result 255)))`
- sig: `[x: int p: int] -> int`
- does: One filtered byte: `x - p` modulo 256. The dividend `x - p + 256` is at least 1, so `mod` means the same under every sign convention.

### recon-v
- pre: `(and (and (>= f 0) (<= f 255)) (and (>= p 0) (<= p 255)))`
- post: `(and (= result (mod (+ f p) 256)) (and (>= result 0) (<= result 255)))`
- sig: `[f: int p: int] -> int`
- does: One reconstructed byte: `f + p` modulo 256. The inverse of `filt-v`.

## at-pngf

Level L1 (PNG-FILTER-1). Per-index generators of the filtered stream, filter types 0 to 2, one filter type on every row. Built through the hole workflow (`holed/at-pngf.llmll`, `fills/at-pngf.sexp`). Every input of a filtered byte is a raw byte, so each post fixes the byte exactly: covered target. The raster is `h` rows of `s` bytes: `s` is `w c`, the bytes of one row, `c` is 1 or 3 and `bpp = c`. The generators take `s`, not `w`: with `w` every post holds the product `w c`, and the solver needs more than its default 2048 MB for `sub-at` alone (PNG-FILTER-1 step 1, measured).

### none-at
- pre: `(and (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length buf) (* s h)))))) (and (>= i 0) (< i (* h (+ s 1)))))`
- post: `(and (=> (= (mod i (+ s 1)) 0) (= result 0)) (=> (> (mod i (+ s 1)) 0) (= result (bytes-get buf (- (- i (/ i (+ s 1))) 1)))))`
- sig: `[buf: bytes s: int h: int c: int i: int] -> int`
- does: Byte `i` of the filtered stream of the raster `buf`: `h` rows of `1 + s` bytes, each a filter type byte, then the row filtered with that type. With `r = s + 1`: the type byte when `i mod r = 0`; else `x`, the raw byte at `i - i / r - 1`, minus the predictor modulo 256. Off the image's edge `a`, `b`, `c` are 0 (`bpp = c`). Type 0, None: the predictor is 0.

### sub-at
- pre: `(and (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length buf) (* s h)))))) (and (>= i 0) (< i (* h (+ s 1)))))`
- post: `(and (=> (= (mod i (+ s 1)) 0) (= result 1)) (and (=> (and (> (mod i (+ s 1)) 0) (<= (mod i (+ s 1)) c)) (= result (bytes-get buf (- (- i (/ i (+ s 1))) 1)))) (=> (> (mod i (+ s 1)) c) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c))) 256) 256)))))`
- sig: `[buf: bytes s: int h: int c: int i: int] -> int`
- does: Byte `i` of the filtered stream of the raster `buf`: `h` rows of `1 + s` bytes, each a filter type byte, then the row filtered with that type. With `r = s + 1`: the type byte when `i mod r = 0`; else `x`, the raw byte at `i - i / r - 1`, minus the predictor modulo 256. Off the image's edge `a`, `b`, `c` are 0 (`bpp = c`). Type 1, Sub: the predictor is `a`.

### up-at
- pre: `(and (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length buf) (* s h)))))) (and (>= i 0) (< i (* h (+ s 1)))))`
- post: `(and (=> (= (mod i (+ s 1)) 0) (= result 2)) (and (=> (and (> (mod i (+ s 1)) 0) (< i (+ s 1))) (= result (bytes-get buf (- (- i (/ i (+ s 1))) 1)))) (=> (and (> (mod i (+ s 1)) 0) (>= i (+ s 1))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) 256) 256)))))`
- sig: `[buf: bytes s: int h: int c: int i: int] -> int`
- does: Byte `i` of the filtered stream of the raster `buf`: `h` rows of `1 + s` bytes, each a filter type byte, then the row filtered with that type. With `r = s + 1`: the type byte when `i mod r = 0`; else `x`, the raw byte at `i - i / r - 1`, minus the predictor modulo 256. Off the image's edge `a`, `b`, `c` are 0 (`bpp = c`). Type 2, Up: the predictor is `b`.

## at-avgk

Level L1 (PNG-FILTER-1). The interior kernel of filter type 3, Average, indexed by `k`, the index of the raw byte. Built through the hole workflow (`holed/at-avgk.llmll`, `fills/at-avgk.sexp`). Covered target. `at-avg.avg-at` calls it where both neighbours are in the image. A module of its own: with this kernel split out, `avg-at` verifies in 18 s at 0.8 GB and its sampled mutants stay under 1.5 GB; as one function, 3 of its 8 sampled mutants stopped at the 2048 MB limit (PNG-FILTER-1 planning, measured).

### avg-k
- pre: `(and (and (>= s 1) (or (= c 1) (= c 3))) (and (>= (- k s) 0) (and (>= (- k c) 0) (< k (bytes-length buf)))))`
- post: `(= result (mod (+ (- (bytes-get buf k) (/ (+ (bytes-get buf (- k c)) (bytes-get buf (- k s))) 2)) 256) 256))`
- sig: `[buf: bytes s: int c: int k: int] -> int`
- does: One Average-filtered byte at the raw index `k`: `x = buf[k]`, `a = buf[k - c]`, `b = buf[k - s]`, and the result is `x - (a + b) / 2` modulo 256, with `/` rounding down. It does not check that `k - c` is in the row of `k`; its caller does.

## at-avg

Level L1, after `at-avgk` (PNG-FILTER-1). The per-index generator of filter type 3, Average, as `at-pngf`. Built through the hole workflow (`holed/at-avg.llmll`, `fills/at-avg.sexp`). Covered target. Its own module: with the three `at-pngf` generators in one module the solver needs more than 2048 MB (measured). Where both neighbours are in the image it calls `at-avgk.avg-k`.

### avg-at
- pre: `(and (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length buf) (* s h)))))) (and (>= i 0) (< i (* h (+ s 1)))))`
- post: `(and (=> (= (mod i (+ s 1)) 0) (= result 3)) (and (=> (and (and (> (mod i (+ s 1)) 0) (<= (mod i (+ s 1)) c)) (< i (+ s 1))) (= result (bytes-get buf (- (- i (/ i (+ s 1))) 1)))) (and (=> (and (> (mod i (+ s 1)) c) (< i (+ s 1))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (/ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) 2)) 256) 256))) (and (=> (and (and (> (mod i (+ s 1)) 0) (<= (mod i (+ s 1)) c)) (>= i (+ s 1))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (/ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) 2)) 256) 256))) (=> (and (> (mod i (+ s 1)) c) (>= i (+ s 1))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (/ (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) 2)) 256) 256)))))))`
- sig: `[buf: bytes s: int h: int c: int i: int] -> int`
- does: Byte `i` of the filtered stream of the raster `buf`: `h` rows of `1 + s` bytes, each a filter type byte, then the row filtered with that type. With `r = s + 1`: the type byte when `i mod r = 0`; else `x`, the raw byte at `i - i / r - 1`, minus the predictor modulo 256. Off the image's edge `a`, `b`, `c` are 0 (`bpp = c`). Type 3, Average: the predictor is `(a + b) / 2`, rounded down.

## pngunf

Level L1 (PNG-FILTER-1). Reconstruction: the inverse of the PNG row filters. Built through the hole workflow (`holed/pngunf.llmll`, `fills/pngunf.sexp`). It imports `pngf` only, never a generator, so it is filled before `at-paeth` and does not depend on it. `unfilter` is `def-shell` and shape-verified (F1); an agent may split it with `llmll refine`, and a split function takes its class rules. It takes `s`, the bytes of one row (`w c`).

### unfilter
- pre: `(and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length f) (* h (+ s 1)))))))`
- post: `(or (= (bytes-length result) 0) (= (bytes-length result) (* s h)))`
- sig: `[f: bytes s: int h: int c: int] -> bytes`
- does: The raster reconstructed from the filtered stream `f` (PNG section 9): row by row, each byte `pngf.recon-v` of the filtered byte and the predictor of the row's type byte, where `a` and `c` are reconstructed bytes and 0 off the edge. No bytes when a type byte is above 4. `pngf.paeth-v`, `pngf.avg-v` and `pngf.recon-v` give the predictors and the bytes. Sequential (Sub, Average and Paeth read the reconstructed byte to the left), so not a `bytes-tabulate`; `def-shell` and shape-verified (F1).

## at-paeth

Level L1 (PNG-FILTER-1). The per-index generator of filter type 4, Paeth, as `at-pngf`. Built through the hole workflow (`holed/at-paeth.llmll`, `fills/at-paeth.sexp`). Covered target.

### paeth-at
- pre: `(and (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length buf) (* s h)))))) (and (>= i 0) (< i (* h (+ s 1)))))`
- post: `(and (=> (= (mod i (+ s 1)) 0) (= result 4)) (and (=> (and (and (> (mod i (+ s 1)) 0) (<= (mod i (+ s 1)) c)) (< i (+ s 1))) (= result (bytes-get buf (- (- i (/ i (+ s 1))) 1)))) (and (=> (and (> (mod i (+ s 1)) c) (< i (+ s 1))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c))) 256) 256))) (and (=> (and (and (> (mod i (+ s 1)) 0) (<= (mod i (+ s 1)) c)) (>= i (+ s 1))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) 256) 256))) (and (=> (and (and (> (mod i (+ s 1)) c) (>= i (+ s 1))) (and (<= (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))) (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c))))) (<= (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))) (max (- (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)))) (- (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))))))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c))) 256) 256))) (and (=> (and (and (> (mod i (+ s 1)) c) (>= i (+ s 1))) (and (not (and (<= (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))) (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c))))) (<= (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))) (max (- (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)))) (- (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))))))) (<= (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)))) (max (- (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)))) (- (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))))))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) 256) 256))) (=> (and (and (> (mod i (+ s 1)) c) (>= i (+ s 1))) (and (not (and (<= (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))) (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c))))) (<= (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))) (max (- (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)))) (- (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))))))) (> (max (- (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (- (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)))) (max (- (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s))) (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c)))) (- (* 2 (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) (+ (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) c)) (bytes-get buf (- (- (- i (/ i (+ s 1))) 1) s)))))))) (= result (mod (+ (- (bytes-get buf (- (- i (/ i (+ s 1))) 1)) (bytes-get buf (- (- (- (- i (/ i (+ s 1))) 1) s) c))) 256) 256)))))))))`
- sig: `[buf: bytes s: int h: int c: int i: int] -> int`
- does: Byte `i` of the filtered stream of the raster `buf`: `h` rows of `1 + s` bytes, each a filter type byte, then the row filtered with that type. With `r = s + 1`: the type byte when `i mod r = 0`; else `x`, the raw byte at `i - i / r - 1`, minus the predictor modulo 256. Off the image's edge `a`, `b`, `c` are 0 (`bpp = c`). Type 4, Paeth. On the first row `b = c = 0` and the predictor is `a`; in the first `c` bytes of a row `a = c = 0` and it is `b`; elsewhere it is `pngf.paeth-v a b c`. Its own module: its post is the largest of the item.

## at-paethr

Level L1 (PNG-FILTER-2). The generator `pngfilt.filter` tabulates for filter type 4. `bytes-tabulate` makes its caller prove that the generator's `post` gives a byte (obligation T3, LLMLL.md, `BYTES-TABULATE-1`), and llmll states T3 with the generator's whole `post`: over `at-paeth.paeth-at` (exact, the largest post of the library) `pngfilt.filter` gave no verdict in 900 s (user decision 2026-12-17). So `paethr-at` has `paeth-at`'s `pre` and body, word for word, and states the byte range only. Built through the hole workflow (`holed/at-paethr.llmll`, `fills/at-paethr.sexp`); its body is the body of `fills/at-paeth.sexp` (a test checks this), so the exact statement of what it computes is `paeth-at`'s post, carried by that identity and tested (pngprops, pngff), not proved. Shape-verified (outside the covered target).

### paethr-at
- pre: `(and (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length buf) (* s h)))))) (and (>= i 0) (< i (* h (+ s 1)))))`
- post: `(and (>= result 0) (<= result 255))`
- sig: `[buf: bytes s: int h: int c: int i: int] -> int`
- does: The same byte as `at-paeth.paeth-at` with the same arguments: byte `i` of the raster's filtered stream with filter type 4, Paeth. Its post states that the value is a byte, which is what `bytes-tabulate` asks of a generator.

## pngfilt

Level L2 (PNG-FILTER-1). Whole-image filtering. Built through the hole workflow (`holed/pngfilt.llmll`, `fills/pngfilt.sexp`). `filter` is one `bytes-tabulate` over a generator, like `ops`, and states the length only (shape-verified, outside the covered target). It takes `s`, the bytes of one row (`w c`), as the generators do.

### filter
- pre: `(and (and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (<= (* s h) 268435456) (= (bytes-length buf) (* s h)))))) (and (>= ft 0) (<= ft 4)))`
- post: `(= (bytes-length result) (* h (+ s 1)))`
- sig: `[buf: bytes s: int h: int c: int ft: int] -> bytes`
- does: The filtered stream of the raster with filter type `ft` on every row: one `bytes-tabulate` of length `h (s + 1)` over the generator of `ft` (`at-pngf.none-at`, `at-pngf.sub-at`, `at-pngf.up-at`, `at-avg.avg-at`, `at-paethr.paethr-at`), with the arguments `buf s h c`. Type 4 tabulates `at-paethr.paethr-at`, not `at-paeth.paeth-at` (see section at-paethr).
