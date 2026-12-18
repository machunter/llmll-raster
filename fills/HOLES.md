# The hole log, by node

Written by `tools/holes.py report` from `fills/hole-log.jsonl`. One row per node
(a skeleton hole, depth 0, or a split function). Verdicts in order.

| module | node | depth | parent | swarm attempts | verdicts | agents | sandboxes | refine | last apply |
|---|---|---|---|---|---|---|---|---|---|
| y4m-hdr | is-digit | 0 | - | 1 | PatchSuccess | h01 | is-digit-r1 | none | PatchSuccess |
| y4m-hdr | acc-digit | 0 | - | 1 | PatchSuccess | h02 | acc-digit-r1 | none | PatchSuccess |
| y4m-hdr | magic-byte | 0 | - | 1 | PatchSuccess | h03 | magic-byte-r1 | none | PatchSuccess |
| y4m-hdr | marker-byte | 0 | - | 1 | PatchSuccess | h04 | marker-byte-r1 | none | PatchSuccess |
| y4m-hdr | is-420 | 0 | - | 1 | PatchSuccess | h05 | is-420-r1 | none | PatchSuccess |
| y4m-hdr | frame-size | 0 | - | 1 | PatchSuccess | h06 | frame-size-r1 | none | PatchSuccess |
| y4m-hdr | find-lf | 0 | - | 1 | PatchSuccess | h07 | find-lf-r1 | none | PatchSuccess |
| y4m-hdr | magic-ok | 0 | - | 1 | PatchSuccess | h08 | magic-ok-r1 | none | PatchSuccess |
| y4m-hdr | marker-ok | 0 | - | 1 | PatchSuccess | h09 | marker-ok-r1 | none | PatchSuccess |
| y4m-hdr | find-param | 0 | - | 1 | PatchSuccess | h10 | find-param-r1 | none | PatchSuccess |
| y4m-hdr | num-end | 0 | - | 1 | PatchSuccess | h11 | num-end-r1 | none | PatchSuccess |
| y4m-hdr | num-val | 0 | - | 1 | PatchSuccess | h12 | num-val-r1 | none | PatchSuccess |
| y4m-hdr | field | 0 | - | 1 | PatchSuccess | h13 | field-r1 | none | PatchSuccess |
| y4m | y4m-w | 0 | - | 1 | PatchSuccess | y01 | y4m-w-r1 | none | PatchSuccess |
| y4m | y4m-h | 0 | - | 1 | PatchSuccess | y02 | y4m-h-r1 | none | PatchSuccess |
| y4m | y4m-fn | 0 | - | 1 | PatchSuccess | y03 | y4m-fn-r1 | none | PatchSuccess |
| y4m | y4m-fd | 0 | - | 2 | PatchTypeError, PatchSuccess | y04 | y4m-fd-r1 | none | PatchSuccess |
| y4m | header-end | 0 | - | 2 | PatchVerifyUnavailable, PatchSuccess | y05 | header-end-r1 | hdr-byte: pre `(and (>= i 0) (<= lim (bytes-length buf)))`, post `(and (=> (< i lim) (= result (bytes-get buf i))) (=> (>= i lim) (= result -1)))`; size-code: pre `(and (>= fs 3) (and (>= start 1) (<= start len)))`, post `(and (=> (> fs 268435456) (= result -8)) (and (=> (and (<= fs 268435456) (= (mod (- len start) (+ fs 6)) 0)) (= result start)) (=> (and (<= fs 268435456) (not (= (mod (- len start) (+ fs 6)) 0))) (= result -9))))` | PatchSuccess |
| y4m | hdr-byte | 1 | header-end | 1 | PatchSuccess | y05 | header-end-r1 | none | PatchSuccess |
| y4m | size-code | 1 | header-end | 3 | PatchAuthError, PatchAuthError, PatchSuccess | y05 | header-end-r1 | none | PatchSuccess |
| y4m | frame-count | 0 | - | 1 | PatchSuccess | y06 | frame-count-r1 | none | PatchSuccess |
| y4m | frame-start | 0 | - | 1 | PatchSuccess | y07 | frame-start-r1 | none | PatchSuccess |
| y4m | frame | 0 | - | 1 | PatchSuccess | y08 | frame-r1 | none | PatchSuccess |
| y4m | luma | 0 | - | 1 | PatchSuccess | y09 | luma-r1 | none | PatchSuccess |
| y4m | dec | 0 | - | 6 | PatchNotProved, PatchNotProved, PatchTypeError, PatchSuccess, PatchAuthError, PatchSuccess | y10, y10r2 | dec-r1, dec-r2 | dec-zeros9: pre `(and (>= n 0) (<= n 999999999))`, post `(= (bytes-length result) 9)`; dec-digits9: pre `(and (>= n 0) (<= n 999999999))`, post `(= (bytes-length result) 9)` | PatchSuccess |
| y4m | dec-digits9 | 1 | dec | 1 | PatchSuccess | y10r2 | dec-r2 | dec-zero9: pre `(and (>= n 0) (<= n 999999999))`, post `(= (bytes-length result) 9)` | PatchSuccess |
| y4m | dec-zero9 | 2 | dec-digits9 | 1 | PatchSuccess | y10r2 | dec-r2 | none | PatchSuccess |
| y4m | frames-out | 0 | - | 1 | PatchSuccess | y11 | frames-out-r1 | none | PatchSuccess |
| y4m | encode | 0 | - | 1 | PatchSuccess | y12 | encode-r1 | none | PatchSuccess |
| pngf | paeth-v | 0 | - | 1 | PatchSuccess | p01 | paeth-v-r1 | none | PatchSuccess |
| pngf | avg-v | 0 | - | 1 | PatchSuccess | p02 | avg-v-r1 | none | PatchSuccess |
| pngf | filt-v | 0 | - | 1 | PatchSuccess | p03 | filt-v-r1 | none | PatchSuccess |
| pngf | recon-v | 0 | - | 1 | PatchSuccess | p04 | recon-v-r1 | none | PatchSuccess |
| pngunf | unfilter | 0 | - | 9 | PatchAuthError, PatchSuccess, VerifyFailed, PatchAuthError, PatchSuccess, PatchSuccess, WitnessFailed, PatchSuccess, PatchSuccess, PatchApplyError, PatchSuccess | u01, u01r2, u01r3, u01r4, u01r5, lead | unfilter-r1, unfilter-r2, unfilter-r3, unfilter-r4, unfilter-r5, unfilter-r6 | unf-rows: pre `(and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (<= r h) (and (>= o 0) (and (>= fo 1) (and (or (= r 0) (>= o s)) (= (- (bytes-length f) fo) (+ (- (bytes-length buf) o) (- (- h r) 1)))))))))))`, post `(and (or (= (bytes-length result) 0) (= (bytes-length result) (bytes-length buf))) (and (=> (or (>= r h) (< (- (bytes-length buf) o) s)) (= (bytes-length result) (bytes-length buf))) (and (=> (and (< r h) (and (>= (- (bytes-length buf) o) s) (> (bytes-get f (- fo 1)) 4))) (= (bytes-length result) 0)) (=> (and (= r (- h 1)) (and (>= (- (bytes-length buf) o) s) (<= (bytes-get f (- fo 1)) 4))) (= (bytes-length result) (bytes-length buf))))))`; unf-loop: pre `(and (>= s 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (>= i 0) (and (< i s) (and (>= o i) (and (<= o (bytes-length buf)) (and (or (= r 0) (>= (- o s) i)) (or (= i 0) (and (>= t 0) (<= t 4)))))))))))`, post `(and (or (= (bytes-length result) 0) (= (bytes-length result) (bytes-length buf))) (and (=> (>= o (bytes-length buf)) (= (bytes-length result) (bytes-length buf))) (=> (and (< o (bytes-length buf)) (and (= i 0) (and (< (+ (+ o r) 1) (bytes-length f)) (> (bytes-get f (+ o r)) 4)))) (= (bytes-length result) 0))))`; unf-loop: pre `(and (>= s 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (>= i 0) (and (< i s) (and (>= o i) (and (<= o (bytes-length buf)) (and (or (= r 0) (>= (- o s) i)) (or (= i 0) (and (>= t 0) (<= t 4)))))))))))`, post `(and (or (= (bytes-length result) 0) (= (bytes-length result) (bytes-length buf))) (and (=> (>= o (bytes-length buf)) (= (bytes-length result) (bytes-length buf))) (=> (and (< o (bytes-length buf)) (and (= i 0) (and (< (+ (+ o r) 1) (bytes-length f)) (> (bytes-get f (+ o r)) 4)))) (= (bytes-length result) 0))))`; unf-rows: pre `(and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (<= r h) (and (>= o 0) (and (>= fo 1) (and (or (= r 0) (>= o s)) (= (- (bytes-length f) fo) (+ (- (bytes-length buf) o) (- (- h r) 1)))))))))))`, post `(and (or (= (bytes-length result) 0) (= (bytes-length result) (bytes-length buf))) (and (=> (or (>= r h) (< (- (bytes-length buf) o) s)) (= (bytes-length result) (bytes-length buf))) (and (=> (and (< r h) (and (>= (- (bytes-length buf) o) s) (> (bytes-get f (- fo 1)) 4))) (= (bytes-length result) 0)) (=> (and (= r (- h 1)) (and (>= (- (bytes-length buf) o) s) (<= (bytes-get f (- fo 1)) 4))) (= (bytes-length result) (bytes-length buf))))))`; unf-lines: pre `(and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (<= r h) (and (>= o 0) (and (>= fo 1) (and (or (= r 0) (>= o s)) (= (- (bytes-length f) fo) (+ (- (bytes-length buf) o) (- (- h r) 1)))))))))))`, post `(and (or (= (bytes-length result) 0) (= (bytes-length result) (bytes-length buf))) (and (=> (or (>= r h) (< (- (bytes-length buf) o) s)) (= (bytes-length result) (bytes-length buf))) (and (=> (and (< r h) (and (>= (- (bytes-length buf) o) s) (> (bytes-get f (- fo 1)) 4))) (= (bytes-length result) 0)) (=> (and (= r (- h 1)) (and (>= (- (bytes-length buf) o) s) (<= (bytes-get f (- fo 1)) 4))) (= (bytes-length result) (bytes-length buf))))))`; unf-fit: pre `None`, post `(and (or (= (bytes-length result) 0) (= (bytes-length result) (* s h))) (=> (= (bytes-length out) (* s h)) (= (bytes-length result) (* s h))))`; unf-join: pre `(and (>= s 1) (and (>= h 1) (and (or (= c 1) (= c 3)) (and (>= r 0) (and (<= r h) (and (>= fo 1) (= (bytes-length prev) s)))))))`, post `(and (=> (>= r h) (= (bytes-length result) 0)) (=> (and (< r h) (and (<= (+ fo s) (bytes-length f)) (<= (bytes-get f (- fo 1)) 4))) (>= (bytes-length result) s)))` | PatchSuccess |
| pngunf | unf-fit | 1 | unfilter | 1 | PatchSuccess | lead | unfilter-r6 | none | PatchSuccess |
| pngunf | unf-join | 1 | unfilter | 1 | PatchSuccess | lead | unfilter-r6 | unf-one: pre `(and (>= s 1) (and (or (= c 1) (= c 3)) (and (>= t 0) (and (<= t 4) (and (= (bytes-length buf) s) (and (= (bytes-length prev) s) (and (>= fo 0) (and (<= (+ fo s) (bytes-length f)) (and (>= i (- 0 1)) (< i s))))))))))`, post `(and (= (bytes-length result) s) (and (=> (and (>= i 0) (= t 0)) (= (bytes-get result i) (bytes-get f (+ fo i)))) (and (=> (and (>= i 0) (and (= t 1) (>= i c))) (= (bytes-get result i) (mod (+ (bytes-get f (+ fo i)) (bytes-get result (- i c))) 256))) (and (=> (and (>= i 0) (and (= t 1) (< i c))) (= (bytes-get result i) (bytes-get f (+ fo i)))) (=> (and (>= i 0) (= t 2)) (= (bytes-get result i) (mod (+ (bytes-get f (+ fo i)) (bytes-get prev i)) 256)))))))` | PatchSuccess |
| pngunf | unf-one | 2 | unf-join | 1 | PatchSuccess | lead | unfilter-r6 | none | PatchSuccess |
| at-pngf | none-at | 0 | - | 1 | PatchSuccess | g01 | none-at-r1 | none | PatchSuccess |
| at-pngf | sub-at | 0 | - | 1 | PatchSuccess | g02 | sub-at-r1 | none | PatchSuccess |
| at-pngf | up-at | 0 | - | 1 | PatchSuccess | g03 | up-at-r1 | none | PatchSuccess |
| at-avgk | avg-k | 0 | - | 1 | PatchSuccess | g04 | avg-k-r1 | none | PatchSuccess |
| at-avg | avg-at | 0 | - | 1 | PatchSuccess | g05 | avg-at-r1 | none | PatchSuccess |
| at-paeth | paeth-at | 0 | - | 5 | PatchVerifyUnavailable, PatchVerifyUnavailable, PatchVerifyUnavailable, PatchVerifyUnavailable, VerifyFailed, PatchSuccess | k01, k01r2 | paeth-at-r1, paeth-at-r2, paeth-at-r3 | none | PatchSuccess |
| at-paethr | paethr-at | 0 | - | 1 | PatchSuccess | lead | paethr-at-r1 | none | PatchSuccess |
| pngfilt | filter | 0 | - | 1 | PatchSuccess | lead | filter-r1 | none | PatchSuccess |
