import csv
import json
import requests
import time
from itertools import islice

# Columns that must never be sent to SharePoint
SYSTEM_COLUMNS = {
    "Action", "ID", "Id", "ItemId", "ItemInternalId", "Modified", "Created",
    "Author", "Editor", "GUID", "VersionNumber", "{Identifier}",
    "{IsFolder}", "{Thumbnail}", "{Link}", "{Name}", "{FilenameWithExtension}",
    "{Path}", "{FullPath}", "{HasAttachments}", "{ContentType}",
    "{ContentType}#Id"
}

def is_system_column(col):
    """Detect SharePoint system columns that must not be sent."""
    return (
        col in SYSTEM_COLUMNS
        or col.startswith("{")
        or col.lower().startswith("odata")
        or col.endswith("Claims")
        or col.endswith("#Id")
        or col.endswith("#Claims")
        or col.endswith("#Value")
        or "@odata" in col
    )

def clean_payload(row):
    """Remove SharePoint system/metadata fields + skip empty/lookup blobs."""
    MAX_FIELD_LENGTH = 2000  # SharePoint typical field limit

    cleaned = {}
    for k, v in row.items():
        if not k or not v or not v.strip():
            continue

        # Remove system columns
        if is_system_column(k):
            continue

        # Skip encoded lookup JSON strings
        if v.startswith("{") and v.endswith("}"):
            continue

        # Truncate very long values
        value = v.strip()
        if len(value) > MAX_FIELD_LENGTH:
            value = value[:MAX_FIELD_LENGTH]

        cleaned[k] = value

    return cleaned


def generate_sharepoint_batch_from_rows(rows, base_url, batch_number=1):
    """Generate a batch request from a list of row dictionaries."""
    batch_id = f"batch_{batch_number:04d}"
    changeset_id = f"changeset_{batch_number:04d}"

    output = []
    output.append(f"--{batch_id}")
    output.append(f"Content-Type: multipart/mixed; boundary={changeset_id}")
    output.append("")

    processed_count = 0

    for row in rows:
        action = row.get("Action", "").lower().strip()
        item_id = row.get("ItemId", "").strip() or row.get("ID", "").strip()

        payload = clean_payload(row)

        # Determine request
        if action == "add":
            method = "POST"
            url = base_url
            if_match = False

        elif action == "update" and item_id:
            method = "PATCH"
            url = f"{base_url}({item_id})"
            if_match = True

        elif action == "delete" and item_id:
            method = "DELETE"
            url = f"{base_url}({item_id})"
            if_match = True

        else:
            continue  # Skip invalid rows

        # Request block
        output.append(f"--{changeset_id}")
        output.append("Content-Type: application/http")
        output.append("Content-Transfer-Encoding: binary")
        output.append("")

        output.append(f"{method} {url} HTTP/1.1")

        # Headers
        if method != "DELETE":
            output.append("Content-Type: application/json;odata=nometadata")
        output.append("Accept: application/json;odata=nometadata")

        if if_match:
            output.append("IF-MATCH: *")

        output.append("")

        # Body (empty for delete)
        if method != "DELETE":
            output.append(json.dumps(payload))

        output.append("")
        processed_count += 1

    # Close boundaries
    output.append(f"--{changeset_id}--")
    output.append(f"--{batch_id}--")
    output.append("")

    batch_content = "\n".join(output)

    return batch_content, batch_id, processed_count


def read_csv_in_chunks(csv_file_path, chunk_size=100):
    """Read CSV file and yield chunks of rows."""
    with open(csv_file_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        chunk = []
        for row in reader:
            chunk.append(row)

            if len(chunk) >= chunk_size:
                yield chunk
                chunk = []

        # Yield remaining rows
        if chunk:
            yield chunk


def send_to_power_automate(batch_body, target_url, batch_boundary, pa_webhook_url, batch_num=1):
    """Send the batch payload to Power Automate HTTP trigger."""
    payload = {
        "batchBody": batch_body,
        "targetUrl": target_url,
        "batchBoundary": batch_boundary
    }

    headers = {
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(pa_webhook_url, json=payload, headers=headers, timeout=20)
        response.raise_for_status()

        result = response.json() if response.text else {}

        return {
            "success": True,
            "batch_number": batch_num,
            "status_code": response.status_code,
            "response": result
        }

    except requests.exceptions.Timeout:
        return {
            "success": True,
            "batch_number": batch_num,
            "status": "timeout"
        }

    except requests.exceptions.RequestException as e:
        error_msg = str(e)
        if hasattr(e, 'response') and e.response is not None:
            error_msg = e.response.text

        return {
            "success": False,
            "batch_number": batch_num,
            "error": error_msg
        }


def process_csv_in_batches(csv_file_path, base_url, pa_webhook_url, chunk_size=100, delay_between_batches=2, max_batches=None):
    """Process entire CSV file in batches and send to Power Automate."""

    print(f"\n{'='*60}")
    print(f"Starting batch processing")
    print(f"CSV File: {csv_file_path}")
    print(f"Chunk Size: {chunk_size} rows per batch")
    print(f"Delay Between Batches: {delay_between_batches} seconds")
    if max_batches:
        print(f"Max Batches (TEST MODE): {max_batches}")
    print(f"{'='*60}\n")

    results = []
    batch_number = 1
    total_rows = 0
    total_processed = 0
    failed_batches = []
    timeout_batches = []

    for chunk in read_csv_in_chunks(csv_file_path, chunk_size):
        # Stop if max_batches limit reached
        if max_batches and batch_number > max_batches:
            print(f"⚠ Reached max batch limit ({max_batches}). Stopping.\n")
            break
        total_rows += len(chunk)

        print(f"📦 Batch {batch_number}: Processing {len(chunk)} rows...")

        # Generate batch
        try:
            batch_content, batch_id, processed = generate_sharepoint_batch_from_rows(
                chunk, base_url, batch_number
            )

            if processed == 0:
                print(f"   ⚠ No valid rows in this batch, skipping...")
                batch_number += 1
                continue

            total_processed += processed

            # Save batch to file for debugging
            debug_file = f"batch_{batch_number:04d}.txt"
            with open(debug_file, "w", encoding="utf-8") as f:
                f.write(batch_content)

            print(f"   📄 Saved to {debug_file}")
            print(f"   🚀 Sending to Power Automate...")

            # Send to Power Automate
            result = send_to_power_automate(
                batch_body=batch_content,
                target_url=base_url,
                batch_boundary=batch_id,
                pa_webhook_url=pa_webhook_url,
                batch_num=batch_number
            )

            results.append(result)

            if result.get("status") == "timeout":
                print(f"   ⏱️  Batch {batch_number} timed out (likely successful, verify in PA)")
                timeout_batches.append(batch_number)
            elif result["success"]:
                print(f"   ✅ Batch {batch_number} completed successfully")
                print(f"   📊 Status: {result.get('status_code', 'N/A')}")
            else:
                print(f"   ❌ Batch {batch_number} failed")
                print(f"   ⚠ Error: {result.get('error', 'Unknown error')}")
                failed_batches.append(batch_number)

        except Exception as e:
            print(f"   ❌ Exception in batch {batch_number}: {str(e)}")
            failed_batches.append(batch_number)
            results.append({
                "success": False,
                "batch_number": batch_number,
                "error": str(e)
            })

        # Delay before next batch
        if delay_between_batches > 0:
            print(f"   ⏳ Waiting {delay_between_batches}s before next batch...\n")
            time.sleep(delay_between_batches)

        batch_number += 1

    # Summary
    print(f"\n{'='*60}")
    print(f"PROCESSING COMPLETE")
    print(f"{'='*60}")
    print(f"Total Rows Read: {total_rows}")
    print(f"Total Rows Processed: {total_processed}")
    print(f"Total Batches: {batch_number - 1}")
    print(f"✅ Successful: {len([r for r in results if r['success'] and r.get('status') != 'timeout'])}")
    print(f"⏱️  Timed Out: {len(timeout_batches)} (verify in PA)")
    print(f"❌ Failed: {len(failed_batches)}")

    if timeout_batches:
        print(f"\n⏱️  Timeout Batches: {timeout_batches}")

    if failed_batches:
        print(f"\n❌ Failed Batches: {failed_batches}")

    print(f"{'='*60}\n")

    return results


if __name__ == "__main__":
    # Configuration
    target_url = "https://razrgroup-my.sharepoint.com/personal/communication_razor-group_com/_api/web/lists/GetByTitle('OT_3')/items"
    csv_file = "input_data.csv"  # Processing the full CSV now

    # Power Automate webhook URL
    PA_WEBHOOK_URL = "https://default0922decaaf3c4870acea84b9557b04.6a.environment.api.powerplatform.com:443/powerautomate/automations/direct/workflows/b67ce8f71f8643ca9f389aedd590a7c4/triggers/manual/paths/invoke?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=gNckNGyNWSVsioZAjaGybgowiJ-shdo39WLth0lE6HA"

    # Batch configuration
    CHUNK_SIZE = 50  # Rows per batch (reduced for Power Automate limits)
    DELAY_BETWEEN_BATCHES = 2  # Seconds to wait between batches

    # TEST MODE: Set to a number to limit batches (e.g., 2 for testing), or None for all
    TEST_MODE_MAX_BATCHES = None  # Change to None to process all batches

    # Process the entire CSV in batches
    if TEST_MODE_MAX_BATCHES:
        print(f"⚠ TEST MODE: Processing only first {TEST_MODE_MAX_BATCHES} batches")
        print(f"   Set TEST_MODE_MAX_BATCHES = None to process all\n")

    results = process_csv_in_batches(
        csv_file_path=csv_file,
        base_url=target_url,
        pa_webhook_url=PA_WEBHOOK_URL,
        chunk_size=CHUNK_SIZE,
        delay_between_batches=DELAY_BETWEEN_BATCHES,
        max_batches=TEST_MODE_MAX_BATCHES
    )

    # Limit results if in test mode
    if TEST_MODE_MAX_BATCHES and len(results) >= TEST_MODE_MAX_BATCHES:
        print(f"\n⚠ Test mode completed. Set TEST_MODE_MAX_BATCHES = None to process all batches.")

    # Save results to JSON file
    results_file = "batch_results.json"
    with open(results_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"📄 Detailed results saved to {results_file}")
