# SharePoint List Sync

A Python tool for synchronizing Excel and CSV files with SharePoint lists. Detects changes (additions, updates, deletions) and sends batched operations to SharePoint via HTTP batch requests and Power Automate webhooks.

## Features

- **Change Detection**: Compares old and new CSV/Excel files to identify adds, updates, and deletes
- **Batch Operations**: Groups changes into efficient batch requests (max 50 items per batch)
- **Permission Management**: Handles SharePoint permission columns and user ID parsing
- **Field Mapping**: Configurable column mapping between local files and SharePoint internal field names
- **Power Automate Integration**: Posts batch operations to Power Automate workflows
- **System Column Filtering**: Automatically removes SharePoint system/metadata columns from payloads

## Tech Stack

- **Language**: Python 3
- **Dependencies**: pandas, requests, csv (standard library)
- **Integration**: Power Automate, SharePoint REST API

## Setup

1. Clone the repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure your Power Automate webhook URLs in the scripts (see below)
4. Prepare your CSV/Excel files with an `Action` column (`add`, `update`, or `delete`) and `ItemId` column for updates/deletes

## Configuration

Update these variables in the scripts:
- `POWER_AUTOMATE_URL`: Your Power Automate HTTP trigger endpoint
- `FIELD_MAPPINGS`: Map your CSV columns to SharePoint internal field names
- `PRIMARY_KEY`: The column used to match rows between old and new files
- `BATCH_SIZE`: Number of items per batch (default 50)

## Usage

Compare files and sync changes:
```bash
python compare_and_sync.py
```

Fetch data from SharePoint via Power Automate:
```bash
python fetch_csv.py <list_name>
```

Generate sample test data:
```bash
python gen_csv.py
```

## How It Works

1. Load old and new CSV/Excel files
2. Compare rows using the primary key
3. Identify additions, updates, and deletions
4. Generate SharePoint batch requests with proper HTTP formatting
5. Send batches to Power Automate (with configurable delay between requests)
6. Track results and errors