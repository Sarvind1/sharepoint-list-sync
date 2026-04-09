import csv
import random

def generate_realistic_csv(filename="input_data.csv"):
    # 1. Define Columns (USING YOUR LIST'S INTERNAL NAMES)
    headers = ["Action", "ItemId", "Title", "field_1", "field_2", "field_3"] 

    # 2. Define Data Pools for Random Generation
    # We will map these pools to field_1, field_2, and field_3 content
    departments = ["IT", "HR", "Finance", "Sales", "Legal", "Operations"]
    
    # Let's map these to your field names:
    # field_1: Status (SM_PRD_Status)
    # field_2: Blocker (SM_PRD_Blocker)
    # field_3: Comments (SM_PRD_Comments)
    
    statuses = ["In Progress", "Completed", "Pending Review", "Deferred"]
    blockers = ["None", "Blocked by IT", "Awaiting HR approval", "Pending funding", "Legal review required"]
    comments = ["High priority item.", "Requires follow-up next week.", "Sent to manager.", "Ready for deployment."]

    actions_verbs = ["Review", "Update", "Audit", "Fix", "Deploy", "Analyze"]
    subjects = ["Q3 Financials", "Server Logs", "Onboarding Process", "Client API", "Security Policies"]
    
    rows = []

    # 3. Generate 200 Lines of Data
    for i in range(1, 201):
        
        # --- Randomly pick data to fill the fields ---
        status_data = random.choice(statuses)
        blocker_data = random.choice(blockers)
        comment_data = random.choice(comments)
        subj = random.choice(subjects)

        # --- Logic for Updates (Row 1-10) ---
        if i <= 10:
            action = "update"
            item_id = i
            
            # **FIX: Map generic data to specific field names**
            row_data = {
                "Action": action,
                "ItemId": item_id,
                "Title": f"UPDATE: {random.choice(actions_verbs)} {subj}",
                "field_1": status_data, # SM_PRD_Status
                "field_2": blocker_data, # SM_PRD_Blocker
                "field_3": comment_data  # SM_PRD_Comments
            }

        # --- Logic for Deletes (Row 11-20) ---
        elif i <= 20:
            action = "delete"
            item_id = i
            
            # **FIX: Map generic data to specific field names (even if empty)**
            row_data = {
                "Action": action,
                "ItemId": item_id,
                "Title": "",
                "field_1": "",
                "field_2": "",
                "field_3": ""
            }

        # --- Logic for Adds (Row 21-200) ---
        else:
            action = "add"
            item_id = "" # Empty for new items
            
            # **FIX: Map generic data to specific field names**
            row_data = {
                "Action": action,
                "ItemId": item_id,
                "Title": f"NEW TASK: {random.choice(actions_verbs)} {subj}",
                "field_1": status_data, # SM_PRD_Status
                "field_2": blocker_data, # SM_PRD_Blocker
                "field_3": comment_data  # SM_PRD_Comments
            }

        rows.append(row_data)

    # 4. Write to CSV
    try:
        with open(filename, mode='w', newline='', encoding='utf-8') as csvfile:
            # IMPORTANT: Define DictWriter with the headers list *before* writing
            writer = csv.DictWriter(csvfile, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
        print(f"Success! Generated '{filename}' with 200 rows of list-compatible data.")
    except Exception as e:
        print(f"Error writing CSV: {e}")

if __name__ == "__main__":
    generate_realistic_csv()