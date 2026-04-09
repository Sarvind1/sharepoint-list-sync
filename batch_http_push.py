import csv
import json
import io
from itertools import islice

def generate_sharepoint_batch(csv_file_path, base_url, list_entity_type):
    # 1. Configuration for Boundaries (Matching your example)
    batch_id = "batch_test123"
    changeset_id = "changeset_test456"
    
    # 2. Output Buffer
    output = []

    # 3. Start Batch
    output.append(f"--{batch_id}")
    output.append(f"Content-Type: multipart/mixed; boundary={changeset_id}")
    output.append("") # Empty line required

    try:
        with open(csv_file_path, mode='r', encoding='utf-8-sig') as csvfile:
            reader = csv.DictReader(csvfile)

            for row in islice(reader, 50):
                # Extract Control Columns
                # Assumes CSV has columns: 'Action', 'ItemId' (optional for add), and data columns
                action = row.pop('Action', '').lower()
                item_id = row.pop('ItemId', '')
                
                # Clean up empty keys if any
                data_payload = {k: v for k, v in row.items() if k and v.strip()}

                # Determine Method and URL
                method = ""
                url = base_url
                if_match = False

                if action == 'add':
                    method = "POST"
                    # URL remains the base list URL for adding
                elif action == 'update':
                    method = "PATCH"
                    url = f"{base_url}({item_id})"
                    if_match = True
                elif action == 'delete':
                    method = "DELETE"
                    url = f"{base_url}({item_id})"
                    if_match = True
                else:
                    continue # Skip invalid actions

                # 4. Write Changeset Boundary
                output.append(f"--{changeset_id}")
                output.append("Content-Type: application/http")
                output.append("Content-Transfer-Encoding: binary")
                output.append("") # Empty line

                # 5. Write HTTP Request Line
                output.append(f"{method} {url} HTTP/1.1")
                
                # 6. Write Headers
                # DELETE requests often don't require Content-Type, but standard headers are safer
                if method != "DELETE":
                    output.append("Content-Type: application/json;odata=verbose")
                
                if if_match:
                    output.append("IF-MATCH: *")
                
                output.append("") # Empty line before body

                # 7. Write Body (JSON)
                if method != "DELETE":
                    # Construct Metadata wrapper
                    json_body = {
                        "__metadata": {"type": list_entity_type},
                    }
                    # Merge CSV data into JSON body
                    json_body.update(data_payload)
                    output.append(json.dumps(json_body))
                    output.append("") # Empty line after body
                else:
                    # DELETE has no body, but needs the empty line spacing
                    output.append("")

        # 8. Close Changeset and Batch
        output.append(f"--{changeset_id}--")
        output.append(f"--{batch_id}--")
        output.append("") # Final newline

        return "\n".join(output)

    except FileNotFoundError:
        return "Error: CSV file not found."

# --- Usage Example ---

# 1. Create a dummy CSV for testing
# csv_content = """Action,ItemId,field_1
# update,1,BatchTest1
# update,2,BatchTest2
# """
# # Saving the dummy CSV
# with open("input_data.csv", "w") as f:
#     f.write(csv_content)

# 2. Run the generator
# REPLACE with your actual List URL and Entity Type
# Note: For URL, remove '/items' if you want the script to append it dynamically, 
# but based on your prompt, you provided the full list URL.
target_url = "https://razrgroup-my.sharepoint.com/personal/communication_razor-group_com/_api/web/lists/GetByTitle('OT_3')/items"
entity_type = "SP.Data.HTTP_x005f_ListListItem" 

batch_payload = generate_sharepoint_batch("input_data.csv", target_url, entity_type)

# 3. Print Result
print(batch_payload)

# Optional: Save to file to inspect
with open("batch_output.txt", "w") as f:
    f.write(batch_payload)