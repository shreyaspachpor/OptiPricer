import sys
from glob import glob

from pybind11.setup_helpers import Pybind11Extension, build_ext
from setuptools import setup

unix = sys.platform != "win32"

ext_modules = [
    Pybind11Extension(
        "optipricer._core",
        sorted(glob("src/bindings/*.cpp")),
        include_dirs=["include"],
        # Rebuild when a header changes, not only when a .cpp does
        depends=sorted(glob("include/optipricer/*.hpp") + glob("src/bindings/*.hpp")),
        cxx_std=14,
        # The two -fno flags let sqrt and comparisons vectorize; NaN handling is unaffected
        extra_compile_args=["-O3", "-pthread", "-fno-math-errno", "-fno-trapping-math"] if unix else ["/O2"],
        extra_link_args=["-pthread"] if unix else [],
    ),
]

setup(ext_modules=ext_modules, cmdclass={"build_ext": build_ext}, zip_safe=False)
