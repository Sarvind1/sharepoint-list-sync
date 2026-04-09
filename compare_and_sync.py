"""
Excel Comparison & SharePoint Sync Script
Compares old vs new Excel/CSV files, detects updates/additions/deletions,
and sends batched HTTP requests to Power Automate (max 50 items per batch).
"""

import pandas as pd
import requests
import json
import time
from typing import Optional


# =============================================================================
# CONFIGURATION
# =============================================================================

# Power Automate HTTP trigger URL - UPDATE THIS
POWER_AUTOMATE_URL = "https://default0922decaaf3c4870acea84b9557b04.6a.environment.api.powerplatform.com:443/powerautomate/automations/direct/workflows/12aa65d89329437ebdb0aa53a96e40e6/triggers/manual/paths/invoke?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=0VOtOrzbrDd6jtZAtdx1Bn6PtTqdZ3qZrXhfl2jhJ_4"

# Column mappings: Excel/CSV column -> SharePoint internal field name
FIELD_MAPPINGS = {
    "otif_id": "Title",
    "SM_PRD_Status": "field_1",
    "SM_PRD_Blocker": "field_2",
    "SM_PRD_Comments": "field_3",
}

# Primary key column (used to match rows between old and new)
PRIMARY_KEY = "otif_id"

# SharePoint list metadata type
SP_METADATA_TYPE = "SP.Data.HTTP_x005f_ListListItem"

# Batch size (max items per HTTP request)
BATCH_SIZE = 50

# Delay between batch requests (seconds)
REQUEST_DELAY = 1


# =============================================================================
# FUNCTIONS
# =============================================================================

def load_file(file_path: str) -> pd.DataFrame:
    """Load Excel or CSV file into DataFrame."""
    if file_path.endswith('.csv'):
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            first_line = f.readline()
            if first_line.startswith('ListSchema='):
                df = pd.read_csv(file_path, skiprows=1, encoding='utf-8-sig', dtype=str)
            else:
                df = pd.read_csv(file_path, encoding='utf-8-sig', dtype=str)
    else:
        df = pd.read_excel(file_path, dtype=str)
    
    df.columns = df.columns.str.strip()
    for col in df.columns:
        df[col] = df[col].fillna('').astype(str).str.strip()
        df[col] = df[col].replace('nan', '')
    
    return df


def build_payload(row: pd.Series, item_id: Optional[int] = None) -> dict:
    """Build SharePoint-compatible JSON payload."""
    payload = {
        "__metadata": {"type": SP_METADATA_TYPE}
    }
    
    for csv_col, sp_field in FIELD_MAPPINGS.items():
        value = row.get(csv_col, "")
        str_value = str(value).strip() if pd.notna(value) else ""
        if str_value and str_value.lower() != 'nan':
            payload[sp_field] = str_value
    
    if item_id is not None:
        payload["ID"] = item_id
    
    return payload


def compare_files(old_df: pd.DataFrame, new_df: pd.DataFrame) -> tuple[list, list, list]:
    """
    Compare old and new DataFrames.
    Returns (updates, additions, deletions).
    """
    updates = []
    additions = []
    deletions = []
    
    # Build lookup: primary_key -> (row, id)
    old_lookup = {}
    for idx, row in old_df.iterrows():
        key = str(row[PRIMARY_KEY]).strip()
        old_lookup[key] = {"row": row, "id": idx + 1}  # SharePoint IDs are 1-based
    
    new_lookup = {}
    for _, row in new_df.iterrows():
        key = str(row[PRIMARY_KEY]).strip()
        new_lookup[key] = row
    
    # Find updates and additions
    for key, new_row in new_lookup.items():
        if key in old_lookup:
            old_row = old_lookup[key]["row"]
            item_id = old_lookup[key]["id"]
            
            # Check for changes
            has_changes = False
            for col in FIELD_MAPPINGS.keys():
                if str(old_row.get(col, "")) != str(new_row.get(col, "")):
                    has_changes = True
                    break
            
            if has_changes:
                updates.append(build_payload(new_row, item_id))
        else:
            additions.append(build_payload(new_row))
    
    # Find deletions (in old but not in new)
    for key, old_data in old_lookup.items():
        if key not in new_lookup:
            deletions.append({
                "__metadata": {"type": SP_METADATA_TYPE},
                "ID": old_data["id"],
                "Title": str(old_data["row"].get(PRIMARY_KEY, ""))
            })
    
    return updates, additions, deletions


def batch_items(items: list, batch_size: int) -> list[list]:
    """Split items into batches."""
    return [items[i:i + batch_size] for i in range(0, len(items), batch_size)]


def send_batch(action: str, items: list, batch_num: int, total_batches: int) -> bool:
    """Send a batch to Power Automate."""
    payload = {
        "action": action,
        "items": items
    }
    
    try:
        response = requests.post(
            POWER_AUTOMATE_URL,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        
        if response.status_code in [200, 202]:
            print(f"  ✓ Batch {batch_num}/{total_batches} sent ({len(items)} items)")
            return True
        else:
            print(f"  ✗ Batch {batch_num}/{total_batches} failed - Status {response.status_code}")
            return False
    
    except Exception as e:
        print(f"  ✗ Batch {batch_num}/{total_batches} error: {e}")
        return False


def send_all_batches(action: str, items: list) -> tuple[int, int]:
    """Send all batches for an action. Returns (success_count, fail_count)."""
    if not items:
        return 0, 0
    
    batches = batch_items(items, BATCH_SIZE)
    print(f"\n{action.upper()}: {len(items)} items in {len(batches)} batch(es)")
    
    success = 0
    failed = 0
    
    for i, batch in enumerate(batches, 1):
        if send_batch(action, batch, i, len(batches)):
            success += len(batch)
        else:
            failed += len(batch)
        
        if i < len(batches):
            time.sleep(REQUEST_DELAY)
    
    return success, failed


def main(old_file: str, new_file: str):
    """Main function."""
    print(f"Loading old file: {old_file}")
    old_df = load_file(old_file)
    print(f"  → {len(old_df)} rows")
    
    print(f"Loading new file: {new_file}")
    new_df = load_file(new_file)
    print(f"  → {len(new_df)} rows")
    
    print("\nComparing files...")
    updates, additions, deletions = compare_files(old_df, new_df)
    
    print(f"\nChanges detected:")
    print(f"  Updates:   {len(updates)}")
    print(f"  Additions: {len(additions)}")
    print(f"  Deletions: {len(deletions)}")
    
    total_changes = len(updates) + len(additions) + len(deletions)
    if total_changes == 0:
        print("\nNo changes detected.")
        return
    
    # Preview mode if URL not configured
    if POWER_AUTOMATE_URL == "YOUR_POWER_AUTOMATE_HTTP_TRIGGER_URL":
        print("\n⚠ Set POWER_AUTOMATE_URL to send requests!")
        print("\nSample payloads:\n")
        
        if updates:
            print(f"--- UPDATES (showing first 2 of {len(updates)}) ---")
            sample = {"action": "update", "items": updates[:2]}
            print(json.dumps(sample, indent=2))
        
        if additions:
            print(f"\n--- ADDITIONS (showing first 2 of {len(additions)}) ---")
            sample = {"action": "add", "items": additions[:2]}
            print(json.dumps(sample, indent=2))
        
        if deletions:
            print(f"\n--- DELETIONS (showing first 2 of {len(deletions)}) ---")
            sample = {"action": "delete", "items": deletions[:2]}
            print(json.dumps(sample, indent=2))
        
        return
    
    # Send batches
    print("\nSending to Power Automate...")
    
    total_success = 0
    total_failed = 0
    
    for action, items in [("update", updates), ("add", additions), ("delete", deletions)]:
        s, f = send_all_batches(action, items)
        total_success += s
        total_failed += f
    
    print(f"\n{'='*50}")
    print(f"Complete! Success: {total_success}, Failed: {total_failed}")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) >= 3:
        old_file = sys.argv[1]
        new_file = sys.argv[2]
    else:
        old_file = "old.csv"
        new_file = "new.csv"
    
    main(old_file, new_file)