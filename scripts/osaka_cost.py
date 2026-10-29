"""Read AWS public price catalog through Pricing GetProducts; never provision resources.
Includes observed Spot prices per selected AZ; not a full bill or budget ceiling.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess


def prices(profile, service, attributes):
    filters = [{"Type": "TERM_MATCH", "Field": key, "Value": value} for key, value in attributes.items()]
    result = subprocess.run(["aws", "pricing", "get-products", "--profile", profile, "--region", "us-east-1", "--service-code", service, "--filters", json.dumps(filters), "--output", "json", "--no-cli-pager", "--cli-connect-timeout", "5", "--cli-read-timeout", "20"], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if result.returncode:
        raise RuntimeError(f"Price catalog read failed: {service}")
    rates = []
    for raw in json.loads(result.stdout)["PriceList"]:
        product = json.loads(raw)
        for term in product.get("terms", {}).get("OnDemand", {}).values():
            for dimension in term["priceDimensions"].values():
                rates.append({"usd": float(dimension["pricePerUnit"]["USD"]), "unit": dimension["unit"], "description": dimension["description"], "usage": product["product"]["attributes"].get("usagetype", ""), "sku": product["product"]["sku"]})
    return rates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--config", default=str(Path(__file__).resolve().parents[1] / "aws/terraform/environments/osaka/preflight/deployment.example.json"))
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8-sig"))
    if config["region"] != "ap-northeast-3":
        raise ValueError("This price comparison is Osaka-only")
    quantities = {k: v["desired_size"] for k, v in config["foundation"]["node_group_configs"].items()}
    if quantities != {"platform": 1, "service": 1, "observability": 0, "gitops": 1}:
        raise ValueError("Re-review pricing model after changing the selected 1/1/0/1 capacity")
    foundation = config["foundation"]
    if config["capacity_decision"]["compute_az"] != foundation["network"]["azs"][0]:
        raise ValueError("Compute AZ must match the actual first-subnet worker placement")
    if foundation["single_nat_gateway"] is not True or foundation["replica_instance_class"] != "db.t3.micro" or foundation["replica_multi_az"] is not False:
        raise ValueError("Re-review pricing model after changing single NAT / db.t3.micro / Single-AZ replica")
    common = {"location": "Asia Pacific (Osaka)"}
    compute = {**common, "operatingSystem": "Linux", "tenancy": "Shared", "preInstalledSw": "NA", "capacitystatus": "Used"}
    specifications = {
        "platform": ("AmazonEC2", {**compute, "instanceType": "t3.medium"}, 1),
        "gitops": ("AmazonEC2", {**compute, "instanceType": "t3.medium"}, 1),
        "nat": ("AmazonEC2", {"usagetype": "APN3-NatGateway-Hours"}, 1),
        "replica": ("AmazonRDS", {**common, "instanceType": "db.t3.micro", "databaseEngine": "PostgreSQL", "deploymentOption": "Single-AZ"}, 1),
        "eks_standard": ("AmazonEKS", {"usagetype": "APN3-AmazonEKS-Hours:perCluster"}, 1),
        "alb": ("AWSELB", {**common, "operation": "LoadBalancing:Application", "usagetype": "APN3-LoadBalancerUsage"}, 1),
    }
    items = {}
    for name, (service, filters, quantity) in specifications.items():
        rate = [r for r in prices(args.profile, service, filters) if r["unit"] in ("Hrs", "Hours")]
        distinct = {r["usd"] for r in rate}
        items[name] = {"quantity": quantity, "rates": rate, "usd_per_hour": next(iter(distinct)) * quantity if len(distinct) == 1 else None}
    # Start time=now returns the price effective at the boundary for every AZ.
    # This is an observation, never a future price guarantee or capacity assurance.
    observed_at = datetime.now(timezone.utc).isoformat()
    result = subprocess.run(["aws", "ec2", "describe-spot-price-history", "--profile", args.profile, "--region", "ap-northeast-3", "--instance-types", "t3.medium", "--product-descriptions", "Linux/UNIX", "--start-time", observed_at, "--output", "json", "--no-cli-pager", "--cli-connect-timeout", "5", "--cli-read-timeout", "20"], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if result.returncode:
        raise RuntimeError("Spot history metadata read failed")
    selected_azs = [config["capacity_decision"]["compute_az"]]
    latest = {}
    for price in json.loads(result.stdout)["SpotPriceHistory"]:
        az = price["AvailabilityZone"]
        if az in selected_azs and (az not in latest or price["Timestamp"] > latest[az]["effective_since"]):
            latest[az] = {"usd_per_hour": float(price["SpotPrice"]), "effective_since": price["Timestamp"]}
    if set(latest) != set(selected_azs):
        raise ValueError("Missing selected-AZ Spot rates; refuse an incomplete estimate")
    fixed = sum(x["usd_per_hour"] or 0 for x in items.values())
    missing = [k for k, v in items.items() if v["usd_per_hour"] is None]
    if missing:
        raise ValueError(f"Missing/ambiguous hourly prices: {missing}")
    service_range = [min(v["usd_per_hour"] for v in latest.values()), max(v["usd_per_hour"] for v in latest.values())]
    total_range = [round(fixed + v, 6) for v in service_range]
    report = {
        "observed_at": observed_at, "region": "ap-northeast-3", "source": "AWS Pricing GetProducts + EC2 DescribeSpotPriceHistory", "items": items,
        "service_spot": {"instance_type": "t3.medium", "quantity": 1, "selected_azs": latest, "hourly_usd_range": service_range},
        "fixed_hourly_subtotal_usd": round(fixed, 6),
        "selected_hourly_subtotal_usd_range": total_range,
        "24h_usd_range_at_observed_rates": [round(v * 24, 4) for v in total_range],
        "730h_usd_range_at_observed_rates": [round(v * 730, 4) for v in total_range],
        "missing_rates": missing,
        "excluded": ["ALB LCU", "WAF ACL/rules/requests", "node/DB EBS storage and snapshots", "public IPv4", "NAT and cross-region replication data processing/transfer", "KMS/Secrets", "logs/metrics", "extra backup storage", "tax/FX", "T3 Unlimited surplus CPU credits", "surge/temporary resources", "Seoul existing bill"],
        "warning": "Selected platform1 OnDemand +gitops1 OnDemand +service1 Spot; no observability. Not deployment/budget approval or full bill. Spot varies; extrapolation at observed rates only, not forecast. No automatic OnDemand fallback; Spot interruption/capacity shortage can stop service."
    }
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("selected_hourly_subtotal_usd_range", "24h_usd_range_at_observed_rates", "730h_usd_range_at_observed_rates", "missing_rates", "warning")}))


if __name__ == "__main__":
    main()
