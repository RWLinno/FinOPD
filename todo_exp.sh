# Completed runs are commented only after checking their result files.
# Verified outputs/us_chronological.json; legacy six-asset chronological baseline.
# nohup bash scripts/run_us_validation.sh > run_us_validation.log 2>&1 &

# Verified policy_v2_seed42/selection.json and training.jsonl: 64 steps; step 48 selected.
# nohup bash scripts/run_qwen35_training.sh > run_qwen35_training.log 2>&1 &

# Ran separately with FINOPD_EVAL_MODE=base and adapter on two GPUs.
# Verified serial_evaluation/{base,adapter}_{validation,test}.jsonl and adapter_verification.json.
# Accepted aggregate: experiments/policy_evaluation.json; deployment gate remains false.
# nohup bash scripts/run_policy_serial_evaluation.sh > run_policy_serial_evaluation.log 2>&1 &

# Verified experiments/quant_validation_grid.json, selected_profile.json and registry.json.
# Full private ledgers: runtime/quant_holdout_public.json and runtime/quant_holdout_private.json.
# nohup bash scripts/run_quant_validation.sh > run_quant_validation.log 2>&1 &
