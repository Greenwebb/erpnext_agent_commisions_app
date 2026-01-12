# Tigress Agents Commissions (ERPNext v15+)

Commission-based payroll extensions for Tigress agents. Designed for ERPNext v15+
and safe to install on sites without HRMS. Payroll hooks will no-op until HRMS
is installed.

## Requirements
- ERPNext v15+ (Frappe v15+)
- HRMS optional (features disable themselves when HRMS is missing)

## Install
1) `bench get-app https://github.com/Greenwebb/erpnext_agent_commisions_app.git`
2) `bench --site <site> install-app tigress_agents_commissions`
3) `bench --site <site> migrate`

## Notes
- This app is intended to ship with fixtures and DocTypes for Tigress agent commissions.
- If HRMS is not installed, payroll hooks are skipped to avoid errors.

## Included DocTypes
- Agent Type Setup
- Monthly Transaction Volume
- Monthly Performance vs Target
- KPI Scorecard
- Payroll Configuration
