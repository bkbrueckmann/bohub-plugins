from app.models.cve import CVEFinding, CVEScanResult
from app.services.inventory_collector import collect_inventory
from app.services.osv_client import query_osv


async def run_cve_scan() -> CVEScanResult:
    inventory = collect_inventory()
    findings: list[CVEFinding] = []
    for item in inventory:
        findings.extend(await query_osv(item.name, item.version))
    return CVEScanResult(total_packages=len(inventory), findings=findings)


async def run_daily_scan() -> CVEScanResult:
    return await run_cve_scan()
