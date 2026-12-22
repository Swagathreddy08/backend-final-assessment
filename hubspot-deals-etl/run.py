import argparse
import os
from services.extraction_service import run_extraction

def main():
    import dlt
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--scan", required=True)
    args = parser.parse_args()
    token = os.environ.get("HUBSPOT_ACCESS_TOKEN")
    if not token:
        parser.error("Set HUBSPOT_ACCESS_TOKEN in your local environment")
    pipeline = dlt.pipeline(pipeline_name="hubspot_deals", destination="postgres", dataset_name="hubspot_crm")
    print(run_extraction(token, args.tenant, args.scan, ".checkpoints", pipeline))

if __name__ == "__main__":
    main()
