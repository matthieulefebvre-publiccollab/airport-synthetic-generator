"""Dataclasses that render synthetic FAA NAS / FIXM 3.0 ``FlightMessageType``.

The XML is emitted with hand-built templates (not an XML library) so the
namespace prefixes, attribute order, and indentation match the samples in
``lawa/data`` as closely as practical. Each :meth:`Flight.to_xml` returns a
complete, standalone document (declaration + ``MessageCollection``), exactly
like one sample file.
"""
from __future__ import annotations

from dataclasses import dataclass, field


# --------------------------------------------------------------------------- #
# Route waypoints (agreed/route/estimatedElapsedTime)
# --------------------------------------------------------------------------- #
@dataclass
class Waypoint:
    elapsed_min: int
    fir: str | None = None                  # region form (airspaceType="FIR")
    lat: float | None = None                # point form (lat/lon)
    lon: float | None = None

    def to_xml(self) -> str:
        et = _elapsed(self.elapsed_min)
        if self.fir is not None:
            return (
                f'                    <estimatedElapsedTime elapsedTime="{et}">\n'
                f"                        <location>\n"
                f'                            <region airspaceType="FIR">{self.fir}</region>\n'
                f"                        </location>\n"
                f"                    </estimatedElapsedTime>\n"
            )
        return (
            f'                    <estimatedElapsedTime elapsedTime="{et}">\n'
            f"                        <location>\n"
            f'                            <point xsi:type="ns2:LocationPointType">\n'
            f'<location srsName="urn:ogc:def:crs:EPSG::4326">\n'
            f"    <pos>{self.lat:.1f} {self.lon:.1f}</pos>\n"
            f"</location>\n"
            f"                            </point>\n"
            f"                        </location>\n"
            f"                    </estimatedElapsedTime>\n"
        )


@dataclass
class Capabilities:
    comm_other: str
    selcal: str
    comm_code: str
    datalink_code: str
    nav_other: str
    nav_code: str
    pbn_code: str
    surv_other: str
    surv_code: str

    def to_xml(self) -> str:
        return (
            '                <capabilities standardCapabilities="STANDARD">\n'
            f'                    <communication otherDataLinkCapabilities="{self.comm_other}" selectiveCallingCode="{self.selcal}">\n'
            f"                        <communicationCode>{self.comm_code}</communicationCode>\n"
            f"                        <dataLinkCode>{self.datalink_code}</dataLinkCode>\n"
            "                    </communication>\n"
            f'                    <navigation otherNavigationCapabilities="{self.nav_other}">\n'
            f"                        <navigationCode>{self.nav_code}</navigationCode>\n"
            f"                        <performanceBasedCode>{self.pbn_code}</performanceBasedCode>\n"
            "                    </navigation>\n"
            f'                    <surveillance otherSurveillanceCapabilities="{self.surv_other}">\n'
            f"                        <surveillanceCode>{self.surv_code}</surveillanceCode>\n"
            "                    </surveillance>\n"
            "                </capabilities>\n"
        )


@dataclass
class Flight:
    # flight element attributes
    centre: str
    timestamp: str                      # ISO8601 Z, ms precision
    # route
    nas_route_text: str
    atc_intended_route: str | None
    waypoints: list[Waypoint]
    # aircraft
    model: str
    wake: str
    perf: str
    heavy: bool
    aircraft_address: str
    registration: str
    capabilities: Capabilities
    # arrival / departure
    arrival_point: str
    arrival_alternate: str | None
    arrival_est: str                    # estimated runway time (Z)
    departure_point: str
    departure_actual: str               # actual runway time (Z)
    # enroute
    alternates: list[str]
    beacon: str
    # identification / status
    computer_id: str
    site_specific_plan_id: str
    callsign: str
    fdps_status: str
    gufi: str
    operator: str
    # supplemental
    name_values: list[tuple[str, str]]
    # altitude / coordination / plan / speed
    altitude_ft: float
    coordination_time: str
    coord_fix: str
    coord_distance: float
    coord_radial: float
    flight_plan_id: str
    flight_plan_remarks: str | None
    requested_airspeed: float
    revised_route_text: str | None = None
    _type: str = field(default="SCHEDULED", init=False)

    # ------------------------------------------------------------------ #
    def to_xml(self) -> str:
        parts: list[str] = []
        parts.append('<?xml version="1.0" encoding="UTF-8"?>')
        parts.append(
            '<ns5:MessageCollection xmlns:ns5="http://www.faa.aero/nas/3.0" '
            'xmlns:ns2="http://www.fixm.aero/base/3.0" '
            'xmlns:ns3="http://www.fixm.aero/flight/3.0" '
            'xmlns:ns4="http://www.fixm.aero/foundation/3.0">\n'
        )
        parts.append(
            '    <message xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xsi:type="ns5:FlightMessageType">\n'
        )
        parts.append(
            f'        <flight xsi:type="ns5:NasFlightType" flightType="{self._type}" '
            f'centre="{self.centre}" source="AH" system="SLC" timestamp="{self.timestamp}">\n'
        )

        # --- agreed / route ------------------------------------------- #
        atc = f' atcIntendedRoute="{self.atc_intended_route}"' if self.atc_intended_route else ""
        parts.append("            <agreed>\n")
        parts.append(
            f'                <route xsi:type="ns5:NasRouteType"{atc} '
            f'nasRouteText="{self.nas_route_text}" initialFlightRules="IFR">\n'
        )
        for wp in self.waypoints:
            parts.append(wp.to_xml())
        parts.append("                </route>\n")
        parts.append("            </agreed>\n")

        # --- aircraftDescription -------------------------------------- #
        heavy_attrs = ' tfmsSpecialAircraftQualifier="HEAVY_JET"' if self.heavy else ""
        qty = ' aircraftQuantity="1"' if self.heavy else ""
        parts.append(
            f'            <aircraftDescription xsi:type="ns5:NasAircraftType" '
            f'equipmentQualifier="L"{heavy_attrs} aircraftAddress="{self.aircraft_address}" '
            f'aircraftPerformance="{self.perf}"{qty} registration="{self.registration}" '
            f'wakeTurbulence="{self.wake}">\n'
        )
        parts.append("                <aircraftType>\n")
        parts.append(f"                    <icaoModelIdentifier>{self.model}</icaoModelIdentifier>\n")
        parts.append("                </aircraftType>\n")
        parts.append(self.capabilities.to_xml())
        parts.append("                <accuracy>\n")
        parts.append('                    <cmsFieldType phase="ARRIVAL" type="RNP" uom="NAUTICAL_MILES">1.0</cmsFieldType>\n')
        parts.append('                    <cmsFieldType phase="ENROUTE" type="RNP" uom="NAUTICAL_MILES">2.0</cmsFieldType>\n')
        parts.append('                    <cmsFieldType phase="DEPARTURE" type="RNP" uom="NAUTICAL_MILES">1.0</cmsFieldType>\n')
        parts.append("                </accuracy>\n")
        parts.append("            </aircraftDescription>\n")

        # --- arrival --------------------------------------------------- #
        parts.append(f'            <arrival xsi:type="ns5:NasArrivalType" arrivalPoint="{self.arrival_point}">\n')
        if self.arrival_alternate:
            parts.append(f'                <arrivalAerodromeAlternate xsi:type="ns2:IcaoAerodromeReferenceType" code="{self.arrival_alternate}"/>\n')
        parts.append("                <runwayPositionAndTime>\n")
        parts.append("                    <runwayTime>\n")
        parts.append(f'                        <estimated time="{self.arrival_est}"/>\n')
        parts.append("                    </runwayTime>\n")
        parts.append("                </runwayPositionAndTime>\n")
        parts.append("            </arrival>\n")

        # --- departure ------------------------------------------------- #
        parts.append(f'            <departure xsi:type="ns5:NasDepartureType" departurePoint="{self.departure_point}">\n')
        parts.append("                <runwayPositionAndTime>\n")
        parts.append("                    <runwayTime>\n")
        parts.append(f'                        <actual time="{self.departure_actual}"/>\n')
        parts.append("                    </runwayTime>\n")
        parts.append("                </runwayPositionAndTime>\n")
        parts.append("            </departure>\n")

        # --- enRoute --------------------------------------------------- #
        parts.append('            <enRoute xsi:type="ns5:NasEnRouteType">\n')
        for alt in self.alternates:
            parts.append(f'                <alternateAerodrome xsi:type="ns2:IcaoAerodromeReferenceType" code="{alt}"/>\n')
        parts.append("                <beaconCodeAssignment>\n")
        parts.append(f"                    <currentBeaconCode>{self.beacon}</currentBeaconCode>\n")
        parts.append("                </beaconCodeAssignment>\n")
        parts.append("            </enRoute>\n")

        # --- identification / status / gufi / operator ---------------- #
        parts.append(
            f'            <flightIdentification xsi:type="ns5:NasFlightIdentificationType" '
            f'computerId="{self.computer_id}" siteSpecificPlanId="{self.site_specific_plan_id}" '
            f'aircraftIdentification="{self.callsign}"/>\n'
        )
        parts.append(f'            <flightStatus xsi:type="ns5:NasFlightStatusType" fdpsFlightStatus="{self.fdps_status}"/>\n')
        parts.append(f'            <gufi codeSpace="urn:uuid">{self.gufi}</gufi>\n')
        parts.append("            <operator>\n")
        parts.append("                <operatingOrganization>\n")
        parts.append(f'                    <organization name="{self.operator}"/>\n')
        parts.append("                </operatingOrganization>\n")
        parts.append("            </operator>\n")

        # --- routeToRevisedDestination (optional) --------------------- #
        if self.revised_route_text:
            parts.append("            <routeToRevisedDestination>\n")
            parts.append(f'                <route xsi:type="ns5:NasRouteType" routeText="{self.revised_route_text}"/>\n')
            parts.append("            </routeToRevisedDestination>\n")

        # --- supplementalData ----------------------------------------- #
        parts.append('            <supplementalData xsi:type="ns5:NasSupplementalDataType">\n')
        parts.append("                <additionalFlightInformation>\n")
        for name, value in self.name_values:
            parts.append(f'                    <nameValue name="{name}" value="{value}"/>\n')
        parts.append("                </additionalFlightInformation>\n")
        parts.append("            </supplementalData>\n")

        # --- assignedAltitude ----------------------------------------- #
        parts.append("            <assignedAltitude>\n")
        parts.append(f'                <simple uom="FEET">{self.altitude_ft:.1f}</simple>\n')
        parts.append("            </assignedAltitude>\n")

        # --- coordination --------------------------------------------- #
        parts.append(
            f'            <coordination coordinationTime="{self.coordination_time}" '
            f'coordinationTimeHandling="E">\n'
        )
        parts.append(f'                <coordinationFix xsi:type="ns2:RelativePointType" fix="{self.coord_fix}">\n')
        parts.append(f'                    <distance uom="NAUTICAL_MILES">{self.coord_distance:.1f}</distance>\n')
        parts.append(f'                    <radial uom="DEGREES">{self.coord_radial:.1f}</radial>\n')
        parts.append("                </coordinationFix>\n")
        parts.append("            </coordination>\n")

        # --- flightPlan ----------------------------------------------- #
        remarks = f' flightPlanRemarks="{self.flight_plan_remarks}"' if self.flight_plan_remarks else ""
        parts.append(f'            <flightPlan{remarks} identifier="{self.flight_plan_id}"/>\n')

        # --- requestedAirspeed ---------------------------------------- #
        parts.append("            <requestedAirspeed>\n")
        parts.append(f'                <nasAirspeed uom="KNOTS">{self.requested_airspeed:.1f}</nasAirspeed>\n')
        parts.append("            </requestedAirspeed>\n")

        # --- close ----------------------------------------------------- #
        parts.append("        </flight>\n")
        parts.append("    </message>\n")
        parts.append("</ns5:MessageCollection>")
        return "".join(parts)


def _elapsed(minutes: int) -> str:
    """ISO8601 duration used by estimatedElapsedTime (P0Y0M0DT{h}H{m}M0S)."""
    h, m = divmod(int(minutes), 60)
    return f"P0Y0M0DT{h}H{m}M0S"
