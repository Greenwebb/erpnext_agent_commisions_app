const sync_company_from_structure = (frm) => {
	if (!frm.doc.salary_structure) {
		frm.set_value("company", null);
		return;
	}

	frappe.db
		.get_value("Salary Structure", frm.doc.salary_structure, "company")
		.then((r) => {
			const company = (r && r.message && r.message.company) || null;
			if (company && frm.doc.company !== company) {
				frm.set_value("company", company);
			}
		});
};

const set_structure_from_agent_type = (frm) => {
	if (!frm.doc.agent_type) {
		frm.set_value("salary_structure", null);
		frm.set_value("company", null);
		return Promise.resolve();
	}

	return frappe
		.call({
			method: "tigress_agents_commissions.utils.config.get_agent_type_salary_structure",
			args: { agent_type: frm.doc.agent_type },
		})
		.then((r) => {
			const structure = (r && r.message) || null;
			if (!structure) {
				frm.set_value("salary_structure", null);
				frm.set_value("company", null);
				return null;
			}

			if (frm.doc.salary_structure !== structure) {
				frm.set_value("salary_structure", structure);
			} else {
				sync_company_from_structure(frm);
			}

			return structure;
		});
};

const load_agent_type_options = (frm) => {
	return frappe
		.call({
			method: "tigress_agents_commissions.utils.config.get_agent_type_options",
			args: { active_only: true },
		})
		.then((r) => {
			const options = (r && r.message) || [];
			if (!options.length) {
				return;
			}

			const joined = options.join("\n");
			frm.set_df_property("agent_type", "options", joined);
		});
};

frappe.ui.form.on("Monthly Commission", {
	refresh(frm) {
		load_agent_type_options(frm);
		frm.add_custom_button(__("Get Employees"), () => {
			if (!frm.doc.payroll_month || !frm.doc.agent_type) {
				frappe.msgprint(__("Set Payroll Month and Agent Type before fetching employees."));
				return;
			}

			const run = () => {
				frm.call("get_employees").then((r) => {
					const message = r.message || {};
					const employees = message.employees || [];
					const blocked = message.blocked || [];

					frm.clear_table("commission_lines");

					employees.forEach((employee) => {
						const row = frm.add_child("commission_lines");
						Object.keys(employee).forEach((key) => {
							row[key] = employee[key];
						});
					});

					frm.refresh_field("commission_lines");

					if (!employees.length) {
						frappe.msgprint(__("No eligible employees found for this month."));
					}

					if (blocked.length) {
						const sourceDocType =
							message.source_doctype || __("Monthly Source Record");
						const blockedLabel = blocked
							.map((row) => {
								const status = row.docstatus === 1 ? __("Submitted") : __("Draft");
								return `${row.employee} (${row.volume}, ${status})`;
							})
							.join(", ");

						frappe.msgprint(
							__(
								"Blocked employees with existing {0}: {1}",
								[sourceDocType, blockedLabel]
							)
						);
					}
				});
			};

			const proceed = () => {
				if ((frm.doc.commission_lines || []).length) {
					frappe.confirm(
						__("Replace existing lines with the fetched employees?"),
						() => run()
					);
				} else {
					run();
				}
			};

			set_structure_from_agent_type(frm)
				.then(() => {
					if (!frm.doc.salary_structure) {
						return;
					}
					proceed();
				})
				.catch(() => {});
		});
	},
	agent_type(frm) {
		set_structure_from_agent_type(frm);
	},
	salary_structure(frm) {
		sync_company_from_structure(frm);
	},
});
