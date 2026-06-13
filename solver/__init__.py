"""AeroSim Pro solver package.

Pure-Python core for STL geometry handling, OpenFOAM case rendering,
post-processing of force coefficients, and a physics-flavoured mock solver
used when a real OpenFOAM installation is not available.
"""

__all__ = [
    "geometry",
    "physics",
    "domain_sizing",
    "render",
    "postprocess",
    "mock_solver",
    "run",
]
