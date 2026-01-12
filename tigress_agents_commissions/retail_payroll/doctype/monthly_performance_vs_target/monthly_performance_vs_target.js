const updatePerformanceRow = (frm, cdt, cdn) => {
	const row = locals[cdt][cdn];
	if (!row) {
		return;
	}
	if (!frm.doc.salary_structure || !frm.doc.month) {
		return;
	}

	return frappe
		.call({
			method:
				"tigress_agents_commissions.retail_payroll.doctype.monthly_performance_vs_target.monthly_performance_vs_target.preview_performance_values",
			args: {
				salary_structure: frm.doc.salary_structure,
				month: frm.doc.month,
				employee: row.employee,
				target_volume: row.target_volume || 0,
				actual_volume: row.actual_volume || 0,
			},
		})
		.then((r) => {
			const values = r.message || {};
			frappe.model.set_value(
				cdt,
				cdn,
				"performance_percentage",
				values.performance_percentage || 0
			);
			frappe.model.set_value(cdt, cdn, "base_tier", values.base_tier || "");
			frappe.model.set_value(cdt, cdn, "base_amount", values.base_amount || 0);
			frappe.model.set_value(cdt, cdn, "commission", values.commission || 0);
			frappe.model.set_value(
				cdt,
				cdn,
				"minimum_gross_applied",
				values.minimum_gross_applied || 0
			);
			frappe.model.set_value(cdt, cdn, "gross_pay", values.gross_pay || 0);
			frappe.model.set_value(
				cdt,
				cdn,
				"grace_period_counter",
				values.grace_period_counter || 0
			);
			frappe.model.set_value(
				cdt,
				cdn,
				"grace_period_status",
				values.grace_period_status || "Reset"
			);
		});
};

const updateAllPerformanceRows = (frm) => {
	(frm.doc.performance_data || []).forEach((row) => {
		updatePerformanceRow(frm, row.doctype, row.name);
	});
};

frappe.ui.form.on("Monthly Performance vs Target", {
	month(frm) {
		updateAllPerformanceRows(frm);
	},
	salary_structure(frm) {
		updateAllPerformanceRows(frm);
	},
});

frappe.ui.form.on("Monthly Performance Data", {
	target_volume(frm, cdt, cdn) {
		updatePerformanceRow(frm, cdt, cdn);
	},
	actual_volume(frm, cdt, cdn) {
		updatePerformanceRow(frm, cdt, cdn);
	},
	employee(frm, cdt, cdn) {
		updatePerformanceRow(frm, cdt, cdn);
	},
});
