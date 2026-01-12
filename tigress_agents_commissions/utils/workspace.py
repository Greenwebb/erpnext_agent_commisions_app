import frappe


OLD_WORKSPACE_NAME = "Retail Payroll Operations"
NEW_WORKSPACE_NAME = "Tigress Commissions"
WORKSPACE_ICON = "badge-dollar-sign"


def rename_workspace_if_needed():
    workspace_updates = {
        "label": NEW_WORKSPACE_NAME,
        "title": NEW_WORKSPACE_NAME,
        "is_hidden": 0,
        "icon": WORKSPACE_ICON,
    }

    if frappe.db.exists("Workspace", NEW_WORKSPACE_NAME):
        frappe.db.set_value(
            "Workspace",
            NEW_WORKSPACE_NAME,
            workspace_updates,
        )

    if not frappe.db.exists("Workspace", OLD_WORKSPACE_NAME):
        return

    if frappe.db.exists("Workspace", NEW_WORKSPACE_NAME):
        frappe.db.set_value(
            "Workspace",
            OLD_WORKSPACE_NAME,
            {"is_hidden": 1},
        )
        return

    frappe.rename_doc("Workspace", OLD_WORKSPACE_NAME, NEW_WORKSPACE_NAME, ignore_permissions=True)
    frappe.db.set_value(
        "Workspace",
        NEW_WORKSPACE_NAME,
        workspace_updates,
    )
