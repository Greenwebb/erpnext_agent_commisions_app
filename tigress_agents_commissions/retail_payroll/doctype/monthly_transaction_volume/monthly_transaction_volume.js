const set_structure_from_agent_type = (frm) => {
	if (!frm.doc.agent_type) {
		frm.set_value("salary_structure", null);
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
				return null;
			}

			if (frm.doc.salary_structure !== structure) {
				frm.set_value("salary_structure", structure);
			}

			return structure;
		});
};

const load_agent_type_options = (frm) => {
	return frappe
		.call({
			method: "tigress_agents_commissions.utils.config.get_agent_type_options",
			args: {
				active_only: true,
				commission_type: "RETAIL_TRANSACTION_COMMISSION",
			},
		})
		.then((r) => {
			const options = (r && r.message) || [];
			if (!options.length) {
				return;
			}

			frm.set_df_property("agent_type", "options", options.join("\n"));
		});
};

const fetch_employees = (frm) => {
	if (!frm.doc.month || !frm.doc.agent_type) {
		frappe.msgprint(__("Set Month and Agent Type before fetching employees."));
		return;
	}

	const run = () => {
		frm.call("get_employees").then((r) => {
			const message = r.message || {};
			const employees = message.employees || [];

			frm.clear_table("transaction_volumes");
			employees.forEach((employee) => {
				const row = frm.add_child("transaction_volumes");
				Object.keys(employee).forEach((key) => {
					row[key] = employee[key];
				});
			});
			frm.refresh_field("transaction_volumes");

			if (!employees.length) {
				frappe.msgprint(__("No eligible employees found for this month."));
			}
		});
	};

	const proceed = () => {
		if ((frm.doc.transaction_volumes || []).length) {
			frappe.confirm(
				__("Replace existing rows with the fetched employees?"),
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
};

frappe.ui.form.on("Monthly Transaction Volume", {
	refresh(frm) {
		load_agent_type_options(frm);
		frm.add_custom_button(__("Fetch Employees"), () => fetch_employees(frm));
	},
	agent_type(frm) {
		set_structure_from_agent_type(frm);
	},
});
