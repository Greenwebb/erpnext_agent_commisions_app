from pathlib import Path

from setuptools import find_packages, setup


base_dir = Path(__file__).parent
about = {}
about_path = base_dir / "tigress_agents_commissions" / "__init__.py"
exec(about_path.read_text(), about)


setup(
    name="tigress_agents_commissions",
    version=about["__version__"],
    description="Commission-based payroll extensions for Tigress agents.",
    author="Tigress Security Limited",
    packages=find_packages(),
    include_package_data=True,
    zip_safe=False,
)
