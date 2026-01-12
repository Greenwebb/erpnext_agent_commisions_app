app_name = "tigress_agents_commissions"
app_title = "Tigress Agents Commissions"
app_publisher = "Tigress Limited"
app_description = "Commission-based payroll extensions for Tigress agents."
app_email = "georgemunganga@gmail.com"
app_license = "MIT"

required_apps = ["erpnext"]

override_doctype_class = {
    "Salary Slip": "tigress_agents_commissions.overrides.salary_slip.RetailSalarySlip"
}

before_install = "tigress_agents_commissions.install.before_install"
after_install = "tigress_agents_commissions.install.after_install"
after_migrate = "tigress_agents_commissions.utils.workspace.rename_workspace_if_needed"

doc_events = {
    "Salary Slip": {
        "validate": "tigress_agents_commissions.hrms_integration.salary_slip.validate",
        "on_submit": "tigress_agents_commissions.hrms_integration.salary_slip.on_submit",
    }
}

fixtures = [
    {
        "dt": "Role",
        "filters": [
            ["name", "in", ["Retail Payroll User", "Retail Payroll Manager"]],
        ],
    },
    {
        "dt": "Custom Field",
        "filters": [
            [
                "name",
                "in",
                [
                    "Salary Slip-retail_monthly_transaction_volume",
                    "Salary Slip-super_monthly_performance_vs_target",
                    "Salary Slip-support_kpi_scorecard",
                ],
            ],
        ],
    },
    {
        "dt": "Workspace",
        "filters": [
            ["name", "=", "Tigress Commissions"],
        ],
    },
    {
        "dt": "Number Card",
        "filters": [
                [
                    "name",
                    "in",
                    [
                        "Submitted Monthly Volumes",
                        "Draft Monthly Volumes",
                    ],
                ],
            ],
        },
]
