import frappe
from frappe import _

from tigress_agents_commissions.utils.hrms import is_hrms_installed
from tigress_agents_commissions.utils.print_format import update_salary_slip_standard_format


MIN_MAJOR_VERSION = 15


def before_install():
    _assert_min_versions()


def after_install():
    if not is_hrms_installed():
        frappe.msgprint(
            _(
                "Tigress Agents Commissions installed. HRMS is not installed, "
                "so payroll hooks are disabled until HRMS is available."
            ),
            alert=True,
        )
    else:
        try:
            update_salary_slip_standard_format()
        except Exception:
            frappe.log_error(
                title="Tigress Agents Commissions: Salary Slip print format update failed",
                message=frappe.get_traceback(),
            )

        frappe.msgprint(
            _(
                "Tigress Agents Commissions installed. Configure Agent Type Setup and Payroll Configuration "
                "to match your HRMS setup."
            ),
            alert=True,
        )

    try:
        from frappe.utils.install import auto_generate_icons_and_sidebar

        auto_generate_icons_and_sidebar()
    except Exception:
        frappe.log_error(
            title="Tigress Agents Commissions: Desktop icons generation failed",
            message=frappe.get_traceback(),
        )


def _assert_min_versions():
    frappe_major = _major_version(frappe.__version__)
    if frappe_major is not None and frappe_major < MIN_MAJOR_VERSION:
        frappe.throw(
            _("Tigress Agents Commissions requires Frappe v{0}+").format(MIN_MAJOR_VERSION)
        )

    erpnext_major = None
    try:
        import erpnext

        erpnext_major = _major_version(erpnext.__version__)
    except Exception:
        erpnext_major = None

    if erpnext_major is not None and erpnext_major < MIN_MAJOR_VERSION:
        frappe.throw(
            _("Tigress Agents Commissions requires ERPNext v{0}+").format(MIN_MAJOR_VERSION)
        )


def _major_version(version_str):
    if not version_str:
        return None

    cleaned = version_str.strip()
    if cleaned.startswith("v"):
        cleaned = cleaned[1:]

    try:
        return int(cleaned.split(".")[0])
    except ValueError:
        return None
