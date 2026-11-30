# IMAGE-LIB-1 contracts

The contract of every library function, copied from the approved plan
(IMAGE-LIB-1, "Contract plan") and from `docs/design/image-library-proposal.md`
Rev 4b, Part A. These clauses are normative. A source clause may not be
weakened, reordered or reworded to make it verify.

`tools/contracts.py` checks every module that has a section here: each `def`
in the source must have an entry, each entry must have a `def`, and each `pre`
and `post` must equal the source clause after whitespace normalisation. `none`
means the function has no such clause.

Format: one `## <module>` section per module, one `### <function>` entry per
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
