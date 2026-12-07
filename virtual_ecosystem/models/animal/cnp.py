"""The :mod:`~virtual_ecosystem.models.animal.cnp` module contains the class for
managing pools of stoichiometric explicit mass: carbon (C), nitrogen (N), and phosphorus
(P).
"""  # noqa: D205

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from virtual_ecosystem.core.configuration import CompiledConfiguration
from virtual_ecosystem.models.soil.microbial_groups import load_enzymes, load_microbes
from virtual_ecosystem.models.soil.model_config import SoilConfiguration


@dataclass
class CNP:
    """A dataclass representing Carbon (C), Nitrogen (N), and Phosphorus (P) mass.

    This class features common operations on CNP mass, including arithmetic
    manipulations, stoichiometric calculations, and ratio/proportion retrieval.

    Attributes:
        C (float): The mass of carbon in the entity [kg].
        N (float): The mass of nitrogen in the entity [kg].
        P (float): The mass of phosphorus in the entity [kg].
    """

    C: float
    N: float
    P: float

    @property
    def total(self) -> float:
        """Calculate the total combined mass of C, N, and P.

        Returns:
            float: The sum of carbon, nitrogen, and phosphorus mass.
        """
        return self.C + self.N + self.P

    def __getitem__(self, key: str) -> float:
        """Allow dictionary-style access to C, N, and P values.

        Args:
            key (str): One of 'C', 'N', or 'P'.

        Returns:
            float: The corresponding element's mass.

        Raises:
            KeyError: If the key is not one of the three valid elements.
        """
        if key not in {"C", "N", "P"}:
            raise KeyError(f"Invalid key: {key}. Must be 'C', 'N', or 'P'.")
        return getattr(self, key)

    def _validate_non_negative(self) -> None:
        """Ensure that no element becomes negative after an update.

        Raises:
            ValueError: If C, N, or P is negative.
        """
        if self.C < 0 or self.N < 0 or self.P < 0:
            raise ValueError(
                f"CNP mass cannot be negative. Current values: "
                f"C={self.C}, N={self.N}, P={self.P}."
            )

    def update(self, *, C: float = 0.0, N: float = 0.0, P: float = 0.0) -> None:
        """Update C, N, and P values. Positive values add; negative values subtract.

        Args:
            C: Amount of carbon to adjust. Defaults to 0.0.
            N: Amount of nitrogen to adjust. Defaults to 0.0.
            P: Amount of phosphorus to adjust. Defaults
             to 0.0.

        """

        self.C += C
        self.N += N
        self.P += P
        self._validate_non_negative()

    @classmethod
    def from_dict(cls, data: dict[str, float]) -> CNP:
        """Create a CNP instance from a dictionary.

        Args:
            data (dict[str, float]): A dictionary containing 'C', 'N', and
                'P' as keys.

        Returns:
            CNP: A new CNP instance with the values from the dictionary.
        """
        return cls(
            C=data.get("C", 0.0),
            N=data.get("N", 0.0),
            P=data.get("P", 0.0),
        )

    def get_ratios(self) -> dict[str, float]:
        """Calculate the Carbon:Nitrogen (C:N) and Carbon:Phosphorus (C:P) ratios.

        TODO: finalize alternative output with jacob

        Returns:
            dict[str, float]: A dictionary containing:
                - "C:N" (float): Carbon-to-nitrogen ratio
                - "C:P" (float): Carbon-to-phosphorus ratio
        """
        return {
            "C:N": self.C / self.N if self.N > 0 else 0.0,
            "C:P": self.C / self.P if self.P > 0 else 0.0,
        }

    def get_proportions(self) -> dict[str, float]:
        """Calculate the proportion of each element relative to the total CNP mass.

        If the total mass is zero, proportions are set to zero to avoid division errors.

        Returns:
            dict[str, float]: A dictionary containing:
                - "C" (float): Proportion of carbon in total mass.
                - "N" (float): Proportion of nitrogen in total mass.
                - "P" (float): Proportion of phosphorus in total mass.
        """
        total_mass = self.total
        return {
            "C": self.C / total_mass if total_mass > 0 else 0.0,
            "N": self.N / total_mass if total_mass > 0 else 0.0,
            "P": self.P / total_mass if total_mass > 0 else 0.0,
        }


def find_microbial_stoichiometries(
    config: CompiledConfiguration,
) -> dict[str, dict[str, float]]:
    """Find the stoichiometries of each microbial functional group.

    This extracts the paths to the soil enzyme and microbe definition files from the
    simulation configuration, loads them in and then uses them to compile a dictionary
    of CN and CP ratios for each microbial group.

    Args:
        config: A compiled Virtual Ecosystem configuration instance.

    Returns:
        A dictionary containing the carbon to nutrient ratios of each microbial
        functional group, for both nitrogen and phosphorus [unitless]
    """

    soil_config: SoilConfiguration = config.get_subconfiguration(
        "soil", SoilConfiguration
    )

    soil_enzymes = load_enzymes(path=Path(soil_config.enzyme_class_definition_path))
    soil_microbes = load_microbes(
        path=Path(soil_config.microbial_group_definition_path),
        enzyme_classes=soil_enzymes,
    )

    return {
        name: {"N": parameters.c_n_ratio, "P": parameters.c_p_ratio}
        for name, parameters in soil_microbes.items()
    }


_DRY_SUM_TOLERANCE: float = 1e-12
"""Absolute tolerance on C_dry + N_dry + P_dry exceeding 1, for float noise."""


@dataclass(frozen=True)
class BodyComposition:
    """Fixed whole-body composition of a functional group.

    This is the single source of truth for both body stoichiometry and the wet:CNP
    mass conversion. ``cnp_fraction_of_dry`` and ``cnp_proportions`` are derived from
    the elemental dry-mass fractions and are never set directly, so they cannot
    disagree with each other.

    C, N and P are the only components with explicit flows. Other dry mass (mostly
    O and H) and water are held in fixed proportion to CNP mass: they appear when
    the body grows and disappear when it loses mass.

    Attributes:
        C_dry: Carbon as a fraction of dry body mass [unitless].
        N_dry: Nitrogen as a fraction of dry body mass [unitless].
        P_dry: Phosphorus as a fraction of dry body mass [unitless].
        water_fraction: Water as a fraction of wet body mass [unitless].
    """

    C_dry: float
    N_dry: float
    P_dry: float
    water_fraction: float

    def __post_init__(self) -> None:
        """Validate the composition fractions.

        Raises:
            ValueError: If any elemental fraction is not in (0, 1), if their sum
                exceeds 1, or if ``water_fraction`` is not in [0, 1).
        """
        for name in ("C_dry", "N_dry", "P_dry"):
            value = getattr(self, name)
            # Written as a negated range so that NaN also fails.
            if not 0.0 < value < 1.0:
                raise ValueError(f"{name} must be in (0, 1), got {value}.")
        if not 0.0 <= self.water_fraction < 1.0:
            raise ValueError(
                f"water_fraction must be in [0, 1), got {self.water_fraction}."
            )
        if self.cnp_fraction_of_dry > 1.0 + _DRY_SUM_TOLERANCE:
            raise ValueError(
                "C_dry + N_dry + P_dry must not exceed 1, got "
                f"{self.cnp_fraction_of_dry}."
            )

    @property
    def cnp_fraction_of_dry(self) -> float:
        """Fraction of dry mass made up of C, N and P [unitless]."""
        return self.C_dry + self.N_dry + self.P_dry

    @property
    def cnp_proportions(self) -> dict[str, float]:
        """C, N and P as fractions of CNP mass, summing to 1 [unitless].

        Each element's share of CNP mass is its share of dry mass divided by the
        CNP share of dry mass, so proportion x cnp_fraction_of_dry recovers the
        input dry-mass fraction exactly.
        """
        f = self.cnp_fraction_of_dry
        return {"C": self.C_dry / f, "N": self.N_dry / f, "P": self.P_dry / f}

    @property
    def wet_per_cnp(self) -> float:
        """Wet mass per unit CNP mass [kg/kg]."""
        # dry = cnp / f and wet = dry / (1 - w), so wet = cnp / (f * (1 - w)).
        return 1.0 / (self.cnp_fraction_of_dry * (1.0 - self.water_fraction))
