from huggingface_hub import snapshot_download

path = snapshot_download(repo_id="theatticusproject/cuad",
                         repo_type="dataset",
                         allow_patterns=[
                             "CUAD_v1/master_clauses.csv",
                             "CUAD_v1/full_contract_txt/*",
                         ],
                         local_dir="data/raw/cuad",
                         )
print(f"Downloaded to: {path}")
