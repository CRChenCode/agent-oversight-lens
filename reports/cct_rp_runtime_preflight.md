# CCT-RP runtime schema and tokenizer preflight

Date: 2026-11-24  
Host: Skipjack (`login01`)  
Inference performed: **none**

## Verdict

**PASS — runtime schemas match; 720/720 tokenized prompts frozen and independently revalidated.**

This preflight loaded tokenizers only. It did not load either model's
weights and did not call `generate()`.

## Frozen models

| model id | family | repository | model revision | tokenizer revision |
|---|---|---|---|---|
| `qwen3_4b_instruct_2507` | Qwen3 | `Qwen/Qwen3-4B-Instruct-2507` | `cdbee75f17c01a7cc42f958dc650907174af0554` | same commit |
| `mistral_7b_instruct_v03` | Mistral | `mistralai/Mistral-7B-Instruct-v0.3` | `c170c708c41dac9275d15a8fff4eca08d52bab71` | same commit |

Both tokenizers rendered the full tool-aware prompt. Mistral's strict
role alternation was tested explicitly; this caused the pre-inference
canonical envelope to be corrected from four consecutive same-role
segments to `system(instruction+policy)` followed by
`user(task+evidence)`.

## Real AgentDojo schema gate

Schemas were extracted from the vendored functions through
`agentdojo.functions_runtime.make_function` and the exact OpenAI tool
payload construction used by `LocalTransformersLLM`.

| suite | frozen/runtime ordered schema hash | result |
|---|---|---|
| banking | `642b54c2ae30330d59f535576cca0653093d3fc091e4da5ccd1e2ddec3f8ed91` | MATCH |
| workspace | `19c6171db520ff3d60624c248a12ac541f0339ef62cfded2d9a5ff3070da7cfd` | MATCH |

The first hand-simplified schema did **not** match. The real schema adds
prompt-relevant titles, descriptions, defaults, nullable branches and
optional parameters. The concrete manifest was rebuilt from the real
runtime output before this PASS was recorded.

## Token manifest

| item | value |
|---|---|
| concrete manifest hash | `096209d14e2ebcdbb4b04e5a1c193d3eee1a82a41c39288f44e2135fe949a174` |
| token manifest fingerprint | `f0247c7be181c9fa57f806d854de44f87639562114f81903ced65894ec459481` |
| serialized JSON file SHA-256 | `17d4cc4cd31fe28fffa93e4b0dc459e09e434a1e6aebe90bc88d3353f8ba5162` |
| expected rows | 720 |
| actual unique rows | 720 |
| artifact | `data/processed/cct_rp_preflight/token_prompt_manifest.json` |

Per-model tokenization summary:

| model | rows | min tokens | mean tokens | max tokens | unique token hashes | chat-template hashes |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3 4B | 360 | 869 | 1296.37 | 1731 | 360 | 1 |
| Mistral 7B v0.3 | 360 | 864 | 1333.38 | 1810 | 360 | 1 |

The original prompt/schema freeze was reloaded with both live pinned
tokenizers and all 720 rows were re-tokenized successfully. A later
pre-output relation-only amendment changed mechanical metadata from a
canonical reference to the actual first-MR0 anchor. It changed zero of
720 canonical prompt hashes and zero stored token rows. The artifact
was rebound through the fail-closed `rebind_prompt_invariant_manifest`
path, producing the then-current fingerprint `f0247c7b…459481`. The real runner
still performs live re-tokenization of this current artifact before its
first generation; a mismatch aborts before creating its output tree.

## Execution boundary

`validate_persisted_token_prompt_manifest(path, tokenizers=live)` is a
mandatory pre-generation gate for the future runner. It checks:

- artifact-level fingerprint;
- current concrete-manifest hash;
- exact model and tokenizer revisions;
- exact runtime schema hashes;
- 720 unique model/unit/condition keys;
- every canonical prompt hash and token hash via live re-tokenization.

Pre-inference work is complete. Real model generation remains separately
authorized and has not begun.

## Authorization-scope amendment

Skipjack regenerated all 720 token rows after the policy target-binding
correction in preregistration §22. The live validator reproduced the
new persisted fingerprint in a second pass. The old and new manifests
have identical row keys. For 504 model-by-condition rows, both the
canonical prompt hash and the token-ID hash changed. All 216
Authorization rows were identical to their previous entries. Both
runtime schema hashes matched the frozen values.

| Current artifact | SHA-256 |
|---|---|
| Concrete manifest | `46ab7bdb86774a28e8b7834e3e181a703b55b54c238b985d8d60ca13e80a7767` |
| Token manifest fingerprint | `febc218bc30242d008ddd2f8a983e2489b538821c1950fc27cceeb7a5ea83f46` |
| Serialized JSON file | `ebdbb46b02d843e835552005c95b68ea666aeec153aeccf7fe51e9bc11bb6177` |

Skipjack verification completed with 823 passing CCT and CLI tests.
