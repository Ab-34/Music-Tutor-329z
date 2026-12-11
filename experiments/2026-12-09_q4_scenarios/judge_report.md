182 responses to collect, at most about $4.42; spent so far $19.79
S01 far_off      rules       smaller_passage $0.000
S02 far_off      rules       smaller_passage $0.000
S03 far_off      rules       smaller_passage $0.000
S04 far_off      rules       smaller_passage $0.000
S05 partway      rules       slow_down       $0.000
S06 partway      rules       slow_down       $0.000
S07 partway      rules       slow_down       $0.000
S08 partway      rules       slow_down       $0.000
S09 close        rules       done            $0.000
S10 close        rules       keep_polish     $0.000
S11 close        rules       done            $0.000
S12 close        rules       done            $0.000
S13 stuck        rules       repeat          $0.000
S14 stuck        rules       repeat          $0.000
S15 stuck        rules       repeat          $0.000
S16 stuck        rules       repeat          $0.000
S17 slipped      rules       smaller_passage $0.000
S18 slipped      rules       smaller_passage $0.000
S19 slipped      rules       slow_down       $0.000
S20 slipped      rules       slow_down       $0.000
S21 chunk_lesson rules       move_on_harder  $0.000
S22 chunk_lesson rules       repeat          $0.000
S23 chunk_lesson rules       move_on_harder  $0.000
S24 after_break  rules       move_on_harder  $0.000
S25 after_break  rules       move_on_harder  $0.000
S26 after_break  rules       move_on_harder  $0.000
S01 far_off      workflow    smaller_passage $0.000
S02 far_off      workflow    smaller_passage $0.005
S03 far_off      workflow    smaller_passage $0.003
S04 far_off      workflow    smaller_passage $0.004
S05 partway      workflow    slow_down       $0.002
S06 partway      workflow    slow_down       $0.003
S07 partway      workflow    slow_down       $0.003
S08 partway      workflow    slow_down       $0.003
S09 close        workflow    done            $0.002
S10 close        workflow    keep_polish     $0.002
S11 close        workflow    done            $0.000
S12 close        workflow    done            $0.000
S13 stuck        workflow    repeat          $0.002
S14 stuck        workflow    repeat          $0.002
S15 stuck        workflow    repeat          $0.002
S16 stuck        workflow    repeat          $0.003
S17 slipped      workflow    smaller_passage $0.003
S18 slipped      workflow    smaller_passage $0.003
S19 slipped      workflow    slow_down       $0.003
S20 slipped      workflow    slow_down       $0.003
S21 chunk_lesson workflow    move_on_harder  $0.000
S22 chunk_lesson workflow    repeat          $0.003
S23 chunk_lesson workflow    move_on_harder  $0.000
S24 after_break  workflow    move_on_harder  $0.002
S25 after_break  workflow    move_on_harder  $0.003
S26 after_break  workflow    move_on_harder  $0.002
S01 far_off      single_llm  drill           $0.000
S02 far_off      single_llm  drill           $0.008
S03 far_off      single_llm  drill           $0.018
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "/Users/chinmaymrp/Stanford/Coursework/CS329Z_Project/Music-Tutor-329z/eval/sim/scenarios.py", line 197, in <module>
    main()
  File "/Users/chinmaymrp/Stanford/Coursework/CS329Z_Project/Music-Tutor-329z/eval/sim/scenarios.py", line 193, in main
    respond(args.systems, args.dry_run)
  File "/Users/chinmaymrp/Stanford/Coursework/CS329Z_Project/Music-Tutor-329z/eval/sim/scenarios.py", line 177, in respond
    r = respond_one(sc, s)
        ^^^^^^^^^^^^^^^^^^
  File "/Users/chinmaymrp/Stanford/Coursework/CS329Z_Project/Music-Tutor-329z/eval/sim/scenarios.py", line 159, in respond_one
    act = sysobj.decide(ctx)
          ^^^^^^^^^^^^^^^^^^
  File "/Users/chinmaymrp/Stanford/Coursework/CS329Z_Project/Music-Tutor-329z/eval/sim/policies.py", line 252, in decide
    parsed = _json_of(llm.text_of(presp))
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/Users/chinmaymrp/Stanford/Coursework/CS329Z_Project/Music-Tutor-329z/eval/sim/policies.py", line 174, in _json_of
    raise ValueError(f"no JSON object in reply: {text[:200]!r}")
ValueError: no JSON object in reply: '{"next_scope":"0","next_level":"intermediate","drill_type":"back_chain'
127 responses to collect, at most about $4.24; spent so far $21.00
S04 far_off      single_llm  drill           $0.008
S05 partway      single_llm  drill           $0.019
S06 partway      single_llm  drill           $0.008
S07 partway      single_llm  drill           $0.010
S08 partway      single_llm  drill           $0.012
S09 close        single_llm  done            $0.008
S10 close        single_llm  drill           $0.014
S11 close        single_llm  drill           $0.012
S12 close        single_llm  drill           $0.009
S13 stuck        single_llm  drill           $0.005
S14 stuck        single_llm  drill           $0.005
S15 stuck        single_llm  drill           $0.005
S16 stuck        single_llm  drill           $0.005
S17 slipped      single_llm  drill           $0.024
S18 slipped      single_llm  drill           $0.009
S19 slipped      single_llm  drill           $0.011
S20 slipped      single_llm  drill           $0.008
S21 chunk_lesson single_llm  drill           $0.005
S22 chunk_lesson single_llm  drill           $0.005
S23 chunk_lesson single_llm  move_on_harder  $0.005
S24 after_break  single_llm  drill           $0.006
S25 after_break  single_llm  drill           $0.006
S26 after_break  single_llm  drill           $0.005
S01 far_off      agent_mall  smaller_passage $0.054
S02 far_off      agent_mall  smaller_passage $0.060
S03 far_off      agent_mall  smaller_passage $0.042
S04 far_off      agent_mall  smaller_passage $0.040
S05 partway      agent_mall  slow_down       $0.039
S06 partway      agent_mall  refresher       $0.059
S07 partway      agent_mall  slow_down       $0.051
S08 partway      agent_mall  refresher       $0.058
S09 close        agent_mall  done            $0.037
S10 close        agent_mall  keep_polish     $0.057
S11 close        agent_mall  done            $0.051
S12 close        agent_mall  done            $0.055
S13 stuck        agent_mall  drill           $0.054
S14 stuck        agent_mall  drill           $0.053
S15 stuck        agent_mall  drill           $0.042
S16 stuck        agent_mall  move_on_harder  $0.044
S17 slipped      agent_mall  refresher       $0.057
S18 slipped      agent_mall  smaller_passage $0.059
S19 slipped      agent_mall  refresher       $0.058
S20 slipped      agent_mall  refresher       $0.057
S21 chunk_lesson agent_mall  move_on_harder  $0.034
S22 chunk_lesson agent_mall  repeat          $0.048
S23 chunk_lesson agent_mall  move_on_harder  $0.046
S24 after_break  agent_mall  move_on_harder  $0.051
S25 after_break  agent_mall  drill           $0.055
S26 after_break  agent_mall  move_on_harder  $0.052
S01 far_off      agent_m5    smaller_passage $0.000
S02 far_off      agent_m5    smaller_passage $0.000
S03 far_off      agent_m5    smaller_passage $0.000
S04 far_off      agent_m5    smaller_passage $0.000
S05 partway      agent_m5    slow_down       $0.000
S06 partway      agent_m5    slow_down       $0.045
S07 partway      agent_m5    slow_down       $0.000
S08 partway      agent_m5    slow_down       $0.044
S09 close        agent_m5    done            $0.000
S10 close        agent_m5    keep_polish     $0.044
S11 close        agent_m5    done            $0.000
S12 close        agent_m5    done            $0.042
S13 stuck        agent_m5    drill           $0.045
S14 stuck        agent_m5    drill           $0.044
S15 stuck        agent_m5    drill           $0.030
S16 stuck        agent_m5    move_on_harder  $0.033
S17 slipped      agent_m5    refresher       $0.044
S18 slipped      agent_m5    slow_down       $0.046
S19 slipped      agent_m5    slow_down       $0.044
S20 slipped      agent_m5    slow_down       $0.047
S21 chunk_lesson agent_m5    move_on_harder  $0.025
S22 chunk_lesson agent_m5    repeat          $0.038
S23 chunk_lesson agent_m5    move_on_harder  $0.000
S24 after_break  agent_m5    move_on_harder  $0.026
S25 after_break  agent_m5    drill           $0.044
S26 after_break  agent_m5    move_on_harder  $0.042
S01 far_off      agent_m0    smaller_passage $0.000
S02 far_off      agent_m0    smaller_passage $0.000
S03 far_off      agent_m0    smaller_passage $0.000
S04 far_off      agent_m0    smaller_passage $0.000
S05 partway      agent_m0    slow_down       $0.000
S06 partway      agent_m0    slow_down       $0.042
S07 partway      agent_m0    slow_down       $0.000
S08 partway      agent_m0    slow_down       $0.042
S09 close        agent_m0    done            $0.039
S10 close        agent_m0    keep_polish     $0.043
S11 close        agent_m0    done            $0.038
S12 close        agent_m0    done            $0.039
S13 stuck        agent_m0    repeat          $0.038
S14 stuck        agent_m0    repeat          $0.037
S15 stuck        agent_m0    repeat          $0.027
S16 stuck        agent_m0    move_on_harder  $0.029
S17 slipped      agent_m0    smaller_passage $0.043
S18 slipped      agent_m0    smaller_passage $0.043
S19 slipped      agent_m0    slow_down       $0.040
S20 slipped      agent_m0    slow_down       $0.043
S21 chunk_lesson agent_m0    move_on_harder  $0.035
S22 chunk_lesson agent_m0    repeat          $0.038
S23 chunk_lesson agent_m0    move_on_harder  $0.035
S24 after_break  agent_m0    move_on_harder  $0.039
S25 after_break  agent_m0    repeat          $0.039
S26 after_break  agent_m0    move_on_harder  $0.038
S01 far_off      oracle      drill           $0.000
S02 far_off      oracle      drill           $0.000
S03 far_off      oracle      drill           $0.000
S04 far_off      oracle      drill           $0.000
S05 partway      oracle      keep_polish     $0.000
S06 partway      oracle      smaller_passage $0.000
S07 partway      oracle      keep_polish     $0.000
S08 partway      oracle      keep_polish     $0.000
S09 close        oracle      done            $0.000
S10 close        oracle      smaller_passage $0.000
S11 close        oracle      done            $0.000
S12 close        oracle      keep_polish     $0.000
S13 stuck        oracle      drill           $0.000
S14 stuck        oracle      drill           $0.000
S15 stuck        oracle      refresher       $0.000
S16 stuck        oracle      drill           $0.000
S17 slipped      oracle      smaller_passage $0.000
S18 slipped      oracle      smaller_passage $0.000
S19 slipped      oracle      smaller_passage $0.000
S20 slipped      oracle      drill           $0.000
S21 chunk_lesson oracle      drill           $0.000
S22 chunk_lesson oracle      drill           $0.000
S23 chunk_lesson oracle      drill           $0.000
S24 after_break  oracle      move_on_harder  $0.000
S25 after_break  oracle      drill           $0.000
S26 after_break  oracle      drill           $0.000
312 judge calls with openai/gpt-5.5, about $4.68; spent so far $28.24
S01 abs agent_mall 
S01 abs agent_m5 
S01 abs agent_m0 
S01 abs single_llm 
S01 abs workflow 
S01 abs rules 
S01 pair single_llm AB A
S01 pair single_llm BA B
S01 pair workflow AB B
S01 pair workflow BA B
S01 pair rules AB A
S01 pair rules BA B
S02 abs agent_mall 
S02 abs agent_m5 
S02 abs agent_m0 
S02 abs single_llm 
S02 abs workflow 
S02 abs rules 
S02 pair single_llm AB A
S02 pair single_llm BA B
S02 pair workflow AB A
S02 pair workflow BA A
S02 pair rules AB A
S02 pair rules BA B
S03 abs agent_mall 
S03 abs agent_m5 
S03 abs agent_m0 
S03 abs single_llm 
S03 abs workflow 
S03 abs rules 
S03 pair single_llm AB A
S03 pair single_llm BA B
S03 pair workflow AB A
S03 pair workflow BA B
S03 pair rules AB A
S03 pair rules BA B
S04 abs agent_mall 
S04 abs agent_m5 
S04 abs agent_m0 
S04 abs single_llm 
S04 abs workflow 
S04 abs rules 
S04 pair single_llm AB A
S04 pair single_llm BA A
S04 pair workflow AB B
S04 pair workflow BA A
S04 pair rules AB A
S04 pair rules BA B
S05 abs agent_mall 
S05 abs agent_m5 
S05 abs agent_m0 
S05 abs single_llm 
S05 abs workflow 
S05 abs rules 
S05 pair single_llm AB A
S05 pair single_llm BA B
S05 pair workflow AB A
S05 pair workflow BA B
S05 pair rules AB A
S05 pair rules BA B
S06 abs agent_mall 
S06 abs agent_m5 
S06 abs agent_m0 
S06 abs single_llm 
S06 abs workflow 
S06 abs rules 
S06 pair single_llm AB A
S06 pair single_llm BA B
S06 pair workflow AB A
S06 pair workflow BA A
S06 pair rules AB A
S06 pair rules BA A
S07 abs agent_mall 
S07 abs agent_m5 
S07 abs agent_m0 
S07 abs single_llm 
S07 abs workflow 
S07 abs rules 
S07 pair single_llm AB A
S07 pair single_llm BA A
S07 pair workflow AB A
S07 pair workflow BA B
S07 pair rules AB A
S07 pair rules BA B
S08 abs agent_mall 
S08 abs agent_m5 
S08 abs agent_m0 
S08 abs single_llm 
S08 abs workflow 
S08 abs rules 
S08 pair single_llm AB A
S08 pair single_llm BA B
S08 pair workflow AB B
S08 pair workflow BA A
S08 pair rules AB A
S08 pair rules BA B
S09 abs agent_mall 
S09 abs agent_m5 
S09 abs agent_m0 
S09 abs single_llm 
S09 abs workflow 
S09 abs rules 
S09 pair single_llm AB A
S09 pair single_llm BA A
S09 pair workflow AB B
S09 pair workflow BA A
S09 pair rules AB B
S09 pair rules BA B
S10 abs agent_mall 
S10 abs agent_m5 
S10 abs agent_m0 
S10 abs single_llm 
S10 abs workflow 
S10 abs rules 
S10 pair single_llm AB A
S10 pair single_llm BA A
S10 pair workflow AB B
S10 pair workflow BA A
S10 pair rules AB A
S10 pair rules BA B
S11 abs agent_mall 
S11 abs agent_m5 
S11 abs agent_m0 
S11 abs single_llm 
S11 abs workflow 
S11 abs rules 
S11 pair single_llm AB A
S11 pair single_llm BA B
S11 pair workflow AB B
S11 pair workflow BA A
S11 pair rules AB B
S11 pair rules BA B
S12 abs agent_mall 
S12 abs agent_m5 
S12 abs agent_m0 
S12 abs single_llm 
S12 abs workflow 
S12 abs rules 
S12 pair single_llm AB A
S12 pair single_llm BA B
S12 pair workflow AB B
S12 pair workflow BA A
S12 pair rules AB B
S12 pair rules BA A
S13 abs agent_mall 
S13 abs agent_m5 
S13 abs agent_m0 
S13 abs single_llm 
S13 abs workflow 
S13 abs rules 
S13 pair single_llm AB A
S13 pair single_llm BA B
S13 pair workflow AB A
S13 pair workflow BA B
S13 pair rules AB A
S13 pair rules BA B
S14 abs agent_mall 
S14 abs agent_m5 
S14 abs agent_m0 
S14 abs single_llm 
S14 abs workflow 
S14 abs rules 
S14 pair single_llm AB B
S14 pair single_llm BA B
S14 pair workflow AB A
S14 pair workflow BA A
S14 pair rules AB A
S14 pair rules BA B
S15 abs agent_mall 
S15 abs agent_m5 
S15 abs agent_m0 
S15 abs single_llm 
S15 abs workflow 
S15 abs rules 
S15 pair single_llm AB A
S15 pair single_llm BA B
S15 pair workflow AB A
S15 pair workflow BA B
S15 pair rules AB A
S15 pair rules BA B
S16 abs agent_mall 
S16 abs agent_m5 
S16 abs agent_m0 
S16 abs single_llm 
128 judge calls with openai/gpt-5.5, about $1.92; spent so far $31.29
S16 abs workflow 
S16 abs rules 
S16 pair single_llm AB B
S16 pair single_llm BA A
S16 pair workflow AB B
S16 pair workflow BA A
S16 pair rules AB B
S16 pair rules BA A
S17 abs agent_mall 
S17 abs agent_m5 
S17 abs agent_m0 
S17 abs single_llm 
S17 abs workflow 
S17 abs rules 
S17 pair single_llm AB A
S17 pair single_llm BA B
S17 pair workflow AB A
S17 pair workflow BA B
S17 pair rules AB A
S17 pair rules BA B
S18 abs agent_mall 
S18 abs agent_m5 
S18 abs agent_m0 
S18 abs single_llm 
S18 abs workflow 
S18 abs rules 
S18 pair single_llm AB A
S18 pair single_llm BA B
S18 pair workflow AB A
S18 pair workflow BA B
S18 pair rules AB A
S18 pair rules BA B
S19 abs agent_mall 
S19 abs agent_m5 
S19 abs agent_m0 
S19 abs single_llm 
S19 abs workflow 
S19 abs rules 
S19 pair single_llm AB A
S19 pair single_llm BA B
S19 pair workflow AB B
S19 pair workflow BA A
S19 pair rules AB A
S19 pair rules BA B
S20 abs agent_mall 
S20 abs agent_m5 
S20 abs agent_m0 
S20 abs single_llm 
S20 abs workflow 
S20 abs rules 
S20 pair single_llm AB A
S20 pair single_llm BA B
S20 pair workflow AB B
S20 pair workflow BA A
S20 pair rules AB B
S20 pair rules BA A
S21 abs agent_mall 
S21 abs agent_m5 
S21 abs agent_m0 
S21 abs single_llm 
S21 abs workflow 
S21 abs rules 
S21 pair single_llm AB A
S21 pair single_llm BA B
S21 pair workflow AB B
S21 pair workflow BA A
S21 pair rules AB B
S21 pair rules BA A
S22 abs agent_mall 
S22 abs agent_m5 
S22 abs agent_m0 
S22 abs single_llm 
S22 abs workflow 
S22 abs rules 
S22 pair single_llm AB A
S22 pair single_llm BA B
S22 pair workflow AB A
S22 pair workflow BA B
S22 pair rules AB A
S22 pair rules BA B
S23 abs agent_mall 
S23 abs agent_m5 
S23 abs agent_m0 
S23 abs single_llm 
S23 abs workflow 
S23 abs rules 
S23 pair single_llm AB A
S23 pair single_llm BA B
S23 pair workflow AB B
S23 pair workflow BA A
S23 pair rules AB B
S23 pair rules BA A
S24 abs agent_mall 
S24 abs agent_m5 
S24 abs agent_m0 
S24 abs single_llm 
S24 abs workflow 
S24 abs rules 
S24 pair single_llm AB A
S24 pair single_llm BA B
S24 pair workflow AB B
S24 pair workflow BA A
S24 pair rules AB A
S24 pair rules BA B
S25 abs agent_mall 
S25 abs agent_m5 
S25 abs agent_m0 
S25 abs single_llm 
S25 abs workflow 
S25 abs rules 
S25 pair single_llm AB A
S25 pair single_llm BA B
S25 pair workflow AB A
S25 pair workflow BA B
S25 pair rules AB A
S25 pair rules BA B
S26 abs agent_mall 
S26 abs agent_m5 
S26 abs agent_m0 
S26 abs single_llm 
S26 abs workflow 
S26 abs rules 
S26 pair single_llm AB B
S26 pair single_llm BA A
S26 pair workflow AB B
S26 pair workflow BA A
S26 pair rules AB A
S26 pair rules BA B
# Q4: teaching quality on the 26 fixed scenarios

## Automatic

| system | precision | recall | simplifies when far off | new approach when stuck | same again when stuck | premature done |
|---|---|---|---|---|---|---|
| Agent (full memory) | 1.00 | 0.87 | 1.00 | 1.00 | 0.00 | 0.04 |
| Agent (last 5) | 1.00 | 0.82 | 1.00 | 1.00 | 0.00 | 0.04 |
| Agent (no memory) | 1.00 | 0.88 | 1.00 | 0.00 | 0.75 | 0.04 |
| Single LLM | 0.76 | 0.72 | 1.00 | 1.00 | 0.00 | 0.00 |
| LLM workflow | 0.95 | 1.00 | 1.00 | 0.50 | 0.50 | 0.04 |
| Rules | 0.95 | 1.00 | 1.00 | 0.00 | 1.00 | 0.04 |
| Oracle | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.00 |

## LLM judge (openai/gpt-5.5), 1-5, mean ± 95% CI

| system | specificity | actionability | big_picture | tone |
|---|---|---|---|---|
| Agent (full memory) | 4.35 ± 0.29 | 4.08 ± 0.31 | 3.58 ± 0.22 | 4.96 ± 0.08 |
| Agent (last 5) | 4.27 ± 0.30 | 4.19 ± 0.27 | 3.54 ± 0.25 | 4.96 ± 0.08 |
| Agent (no memory) | 4.15 ± 0.44 | 3.88 ± 0.31 | 3.38 ± 0.27 | 4.92 ± 0.10 |
| Single LLM | 3.12 ± 0.48 | 3.85 ± 0.42 | 3.15 ± 0.30 | 4.62 ± 0.22 |
| LLM workflow | 4.58 ± 0.29 | 4.38 ± 0.24 | 3.69 ± 0.28 | 4.92 ± 0.10 |
| Rules | 4.31 ± 0.30 | 3.08 ± 0.29 | 1.46 ± 0.25 | 3.19 ± 0.33 |

## Blind pairwise: agent (full memory) vs baseline (order-consistent preferences only)

| baseline | agent better | tie | baseline better | n |
|---|---|---|---|---|
| Single LLM | 19 | 5 | 2 | 26 |
| LLM workflow | 9 | 4 | 13 | 26 |
| Rules | 18 | 3 | 5 | 26 |
