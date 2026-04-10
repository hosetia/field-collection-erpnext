from setuptools import find_packages, setup


version = "1.0.0"


with open("requirements.txt", "r", encoding="utf-8") as f:
    install_requires = [line.strip() for line in f if line.strip() and not line.startswith("#")]


setup(
    name="field_collection",
    version=version,
    description="Field Collection System for ERPNext",
    author="Your Company",
    author_email="dev@yourcompany.com",
    packages=find_packages(),
    include_package_data=True,
    zip_safe=False,
    install_requires=install_requires,
)
