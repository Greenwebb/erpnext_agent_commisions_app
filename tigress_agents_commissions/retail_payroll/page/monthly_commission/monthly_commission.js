frappe.pages["monthly-commission"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Monthly Commission"),
		single_column: true,
	});

	frappe.set_route("List", "Monthly Commission");
};

frappe.pages["monthly-commission"].on_page_show = function () {
	if (frappe.get_route()[0] === "monthly-commission") {
		frappe.set_route("List", "Monthly Commission");
	}
};
