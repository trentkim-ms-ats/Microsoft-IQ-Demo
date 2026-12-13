# Automated Fabric setup for Track 1

[한국어](FABRIC_SETUP.md) · **English**

`deploy_fabric.py` prepares the Fabric resources and files for Track 1 in one command. It defaults to a read-only dry run. It makes changes only with `--apply`.

## What setup does

The integrated script performs these steps in order:

1. Reuses the target workspace by ID or looks it up by name. If the named workspace is missing and `--create-workspace` is set, it creates one on the specified Fabric capacity.
2. Finds and reuses `IQ_Workshop_Lakehouse`, or creates it if missing.
3. Validates the 14 repository CSVs against their SHA-256 hashes and row counts, then uploads them to the Lakehouse `Files/` root.
4. Uploads `load_fabric.py`, `standardization.py`, and `create_ontology_fabric_v2.py` to `Files/` for source loading, column standardization, and Ontology creation and verification.
5. Publishes the original Korean Track 1 and Ontology auto-create notebooks to the workspace. It sets their default Lakehouse and the Ontology notebook's workspace/Lakehouse IDs to the actual targets.
6. Reads the uploaded files and notebook definitions back to verify them, then reports workspace, Lakehouse, file, and notebook IDs.

`workshop.py`, `deploy_fabric.py`, `run_track1.py`, and `upload_fabric_notebooks.py` are local tools and are not uploaded to the Lakehouse. The new OneLake runtime path `create_ontology_fabric_v2.py` does not overwrite the old one.

## Prerequisites

- Python 3.10+ and Azure CLI.
- Use `python3 -m tools.run_demo login azure` for the default Azure/Fabric identity. With a dedicated Fabric B profile, refresh its cache using `python3 -m tools.run_demo login fabric`. For the initial dedicated sign-in, use `python3 -m tools.demo_environment login-fabric`. `login azure` does not refresh the dedicated B cache.
- For an existing workspace, the operator needs the workspace Contributor role.
- To create a workspace, the Fabric administrator must allow workspace creation and the operator needs access to the capacity specified by `--capacity-id`. Assign the new workspace to a supported Fabric capacity.
- OneLake uploads need tokens for the Fabric API and Storage audiences. The script obtains them separately from Azure CLI and neither prints nor saves them.
- See the [Ontology guide](ONTOLOGY_AUTO_CREATE.en.md#prerequisites) for capacity and tenant requirements specific to Ontology Preview.

## Run setup

For the complete demo, use [the full Track 1 setup](#run-all-of-track-1-automatically) below. To deploy resources and files without running the Notebook, review the plan before applying. These commands read the target and login from `.env`.

```bash
python3 track1/deploy_fabric.py
python3 track1/deploy_fabric.py --apply
```

To select another existing workspace explicitly, use `--workspace-id` or `--workspace-name`. To create a workspace, supply an approved `--workspace-name`, `--capacity-id`, and `--create-workspace`. An explicit workspace selection does not use the Lakehouse settings from `.env`. Use `--lakehouse-name` to override the name. Add `--apply` only after reviewing the plan.

To publish only the notebooks, set the existing `FABRIC_WORKSPACE_ID` and `FABRIC_LAKEHOUSE_ID` in `.env`. If `FABRIC_LAKEHOUSE_NAME` is blank, the name defaults to `IQ_Workshop_Lakehouse`. This Lakehouse becomes the default in both notebooks.

```bash
python3 track1/upload_fabric_notebooks.py
python3 track1/upload_fabric_notebooks.py --apply
```

## Safety and retries

- The default dry run reads workspace, Lakehouse, and notebook inventories and verifies the local CSVs without changing Fabric resources or files.
- The script reuses a workspace and Lakehouse with matching names. It does not delete or replace them.
- An existing OneLake file with the same name and contents is skipped. Different contents stop the run without an overwrite. If an interrupted upload is an exact prefix of the source file, the script resumes with only the rest.
- Existing notebooks are skipped by default, even if they reference a different default Lakehouse or contain older code. To replace a notebook definition with the repository version and the new Lakehouse binding, explicitly use `--update-existing-notebooks --apply`. This replaces the whole definition.
- A partial failure does not delete previously created workspaces, Lakehouses, or uploaded files. Inspect the error, then rerun the same command to reuse matching resources and files.
- Fabric API GET timeouts retry the read at most three times. POST operations are not automatically replayed. A notebook run or graph refresh may have completed despite a missing response; reconcile the existing job before rerunning.

## Run all of Track 1 automatically

These commands read the existing workspace and Lakehouse settings from `.env`. After you review the plan and confirm the displayed tenant, setup deploys or updates the notebook and runtime modules, runs the Fabric on-demand notebook job, and waits for completion.

```bash
python3 -m tools.run_demo setup fabric
python3 -m tools.run_demo setup fabric --apply
```

It verifies the source CSV hashes and row counts, preserves the existing `workshop_` tables, and runs Q1–Q5. On success it adds `_ontology_v4` backing tables with the standardization rules applied and updates the complete `IQ_Workshop_Track1_Ontology` definition. Standard Decimal columns use `decimal(38,6)` to match the Ontology properties' precision and scale. Back up any manually added Ontology definitions first. The run does not overwrite or delete original tables or earlier `_ontology` tables. It updates only the two explicitly named OneLake runtime files (`standardization.py`, `create_ontology_fabric_v2.py`) and the applicable notebook definitions. Without `--apply` it performs only a dry run. The signed-in account needs permission to run the notebook and write to the target workspace, Lakehouse, and Ontology.

If `FABRIC_LAKEHOUSE_ID` is set in `.env`, the run verifies that the named Lakehouse matches that ID before uploading files. The last step configures and refreshes the linked GraphModel, then verifies its graph type and two GQL smoke queries. To check a configured graph without changes, use `python3 -m tools.verify_fabric`.

## Setup scripts

| Script | Purpose |
| --- | --- |
| `workshop.py` | Download and validate the original CSVs; analyze Q1–Q5 locally |
| `deploy_fabric.py` | Find or create the workspace and Lakehouse; publish CSVs, Track 1 Python modules, and notebooks |
| `run_track1.py` | Deploy, run the notebook, and configure, refresh, and verify GraphModel |
| `materialize_graph.py` | Configure/refresh GraphModel or verify the existing graph without changes |
| `upload_fabric_notebooks.py` | Publish only the notebooks |
| `load_fabric.py` | Validate and load the original CSVs into Delta tables in a Fabric Spark notebook |
| `standardization.py` | Define source-to-standard column transformations and type rules |
| `create_ontology_fabric.py` | Generate and verify the Ontology model in a Fabric Spark notebook |

Run the full test suite and a basic syntax check:

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile track1/deploy_fabric.py track1/upload_fabric_notebooks.py
```

## Official references

- [Create Workspace REST API](https://learn.microsoft.com/en-us/rest/api/fabric/core/workspaces/create-workspace)
- [Create Lakehouse REST API](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/items/create-lakehouse)
- [OneLake REST API and uploads](https://learn.microsoft.com/en-us/fabric/onelake/onelake-access-api)
- [Notebook definition](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/notebook-definition)
