# POBatchCodes

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI Checks](https://github.com/SchrodingersGat/inventree-po-batch-codes/actions/workflows/ci.yaml/badge.svg?branch=main)](https://github.com/SchrodingersGat/inventree-po-batch-codes/actions/workflows/ci.yaml)

Generate batch codes for stock received against Purchase Orders

## Installation

This plugin is not published to PyPI - it is installed directly from GitHub.

### InvenTree Plugin Manager

From the *Plugins* page in the InvenTree admin center, select *Install Plugin* and enter:

| Field | Value |
| --- | --- |
| Package Name | `inventree-po-batch-codes` |
| Source URL | `git+https://github.com/SchrodingersGat/inventree-po-batch-codes.git` |

The `git+` prefix is required: a plain `https://` URL is treated as a package index rather than a git repository.

### Command Line

To install manually via the command line, run the following command:

```bash
pip install git+https://github.com/SchrodingersGat/inventree-po-batch-codes.git
```

### Plugins File

To install the plugin automatically (e.g. for docker installations), add the following line to your `plugins.txt` file:

```
inventree-po-batch-codes @ git+https://github.com/SchrodingersGat/inventree-po-batch-codes.git
```

To install a specific version, append a tag or commit to the URL, e.g. `...inventree-po-batch-codes.git@v0.1.0`.

## Configuration

1. Create a *Parameter Template* (e.g. `Supplier Code`) which applies to companies
2. Assign the parameter to each supplier, with the supplier code as the value (e.g. `SUP-004`)
3. In the plugin settings, select this template as the **Supplier Code Parameter**
4. Ensure *Enable event integration* is enabled in the global plugin settings (required for **Generate On Receive**)

| Setting | Description |
| --- | --- |
| Supplier Code Parameter | Supplier parameter which provides the supplier code |
| Generate On Receive | Assign a batch code to received items which do not have one |

## Usage

Batch codes for stock received against a Purchase Order are constructed as:

```
<SUPPLIER CODE>_<YYMMDD>_<INITIALS>_<PO REFERENCE>
e.g. SUP-004_260917_ABC_PO-0012
```

- **Supplier code** - value of the supplier code parameter for the PO supplier (omitted if the supplier has no supplier code)
- **YYMMDD** - date the items are received (server timezone)
- **Initials** - first letter of the receiving user's first name, plus the first two letters of their surname (falls back to the first three characters of the username)
- **PO reference** - reference of the Purchase Order

If the supplier does not have a supplier code, the batch code starts at the date instead:

```
<YYMMDD>_<INITIALS>_<PO REFERENCE>
e.g. 260917_ABC_PO-0012
```

Batch codes are generated:

- When receiving items via the web interface, the generated code is offered in the batch code field
- When items are received with no batch code, a background task assigns one using the receiving user and the time the items were received

### Receiving Items

When receiving items against a Purchase Order, the generated batch code is suggested in the *Batch Code* field:

![Batch code suggested in the receive form](docs/receive-form.png)

### Received Stock

Received items which were not assigned a batch code are allocated one automatically:

![Batch codes assigned to received stock](docs/received-stock.png)
