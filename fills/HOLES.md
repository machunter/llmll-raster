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
