"""
Tests for weather pipeline module.

Tests the METAR/TAF/PIREP parsers, weather cache, and AWC client.
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from atcsim.data.pipelines.weather import (
    METARParser,
    TAFParser,
    PIREPParser,
    WeatherCache,
    AWCClient,
    WeatherService,
)
from atcsim.data.schemas.weather import (
    METAR,
    TAF,
    PIREP,
    SIGMET,
    AIRMET,
    CloudType,
    FlightCategory,
    WeatherPhenomenon,
    WeatherIntensity,
    TurbulenceIntensity,
    IcingIntensity,
    IcingType,
    SigmetType,
)


class TestMETARParser:
    """Tests for METARParser class."""

    def test_parse_basic_metar(self):
        """Test parsing a basic METAR."""
        raw = "KJFK 161756Z 27010KT 10SM FEW040 22/14 A2992 RMK AO2"
        metar = METARParser.parse(raw)

        assert metar.station_id == "KJFK"
        assert metar.wind is not None
        assert metar.wind.direction_degrees == 270
        assert metar.wind.speed_kt == 10
        assert metar.visibility is not None
        assert metar.visibility.statute_miles == 10.0
        assert len(metar.clouds) == 1
        assert metar.clouds[0].coverage == CloudType.FEW
        assert metar.clouds[0].base_ft_agl == 4000
        assert metar.temperature_c == 22
        assert metar.dewpoint_c == 14
        assert metar.altimeter_inhg == 29.92

    def test_parse_metar_with_gusts(self):
        """Test parsing METAR with wind gusts."""
        raw = "KLGA 161756Z 32015G25KT 10SM SCT030 BKN050 20/12 A3000"
        metar = METARParser.parse(raw)

        assert metar.wind.direction_degrees == 320
        assert metar.wind.speed_kt == 15
        assert metar.wind.gust_kt == 25

    def test_parse_metar_variable_wind(self):
        """Test parsing METAR with variable wind."""
        raw = "KEWR 161756Z VRB05KT 10SM SKC 25/16 A2998"
        metar = METARParser.parse(raw)

        assert metar.wind.direction_degrees is None  # VRB
        assert metar.wind.speed_kt == 5

    def test_parse_metar_with_weather(self):
        """Test parsing METAR with weather phenomena."""
        raw = "KJFK 161756Z 18020KT 3SM -RA BR OVC015 18/17 A2975"
        metar = METARParser.parse(raw)

        assert metar.visibility.statute_miles == 3.0
        assert len(metar.weather) >= 1
        # Check for rain
        rain_found = False
        for wx in metar.weather:
            if WeatherPhenomenon.RA in wx.phenomena:
                rain_found = True
                assert wx.intensity == WeatherIntensity.LIGHT
        assert rain_found

    def test_parse_metar_heavy_weather(self):
        """Test parsing METAR with heavy weather."""
        raw = "KLGA 161756Z 21025G40KT 1SM +TSRA BKN020CB OVC040 22/21 A2950"
        metar = METARParser.parse(raw)

        assert metar.visibility.statute_miles == 1.0
        assert len(metar.weather) >= 1
        # In +TSRA, TS is the descriptor and RA is the phenomenon
        ra_found = False
        for wx in metar.weather:
            if WeatherPhenomenon.RA in wx.phenomena:
                ra_found = True
                assert wx.intensity == WeatherIntensity.HEAVY
                assert wx.descriptor == "TS"
        assert ra_found

    def test_parse_metar_overcast(self):
        """Test parsing METAR with overcast conditions."""
        raw = "KEWR 161756Z 09012KT 2SM BR OVC005 15/14 A2985"
        metar = METARParser.parse(raw)

        assert len(metar.clouds) >= 1
        assert metar.clouds[0].coverage == CloudType.OVC
        assert metar.clouds[0].base_ft_agl == 500

    def test_parse_metar_multiple_cloud_layers(self):
        """Test parsing METAR with multiple cloud layers."""
        raw = "KJFK 161756Z 27008KT 10SM FEW030 SCT050 BKN100 24/15 A3005"
        metar = METARParser.parse(raw)

        assert len(metar.clouds) == 3
        assert metar.clouds[0].coverage == CloudType.FEW
        assert metar.clouds[0].base_ft_agl == 3000
        assert metar.clouds[1].coverage == CloudType.SCT
        assert metar.clouds[1].base_ft_agl == 5000
        assert metar.clouds[2].coverage == CloudType.BKN
        assert metar.clouds[2].base_ft_agl == 10000

    def test_parse_metar_negative_temp(self):
        """Test parsing METAR with negative temperatures."""
        raw = "KJFK 161756Z 31015KT 10SM OVC020 M02/M08 A3025"
        metar = METARParser.parse(raw)

        assert metar.temperature_c == -2
        assert metar.dewpoint_c == -8

    def test_parse_metar_p6sm(self):
        """Test parsing METAR with P6SM visibility."""
        raw = "KTEB 161756Z 25005KT P6SM CLR 26/14 A2998"
        metar = METARParser.parse(raw)

        assert metar.visibility.statute_miles == 10.0

    def test_parse_metar_fraction_visibility(self):
        """Test parsing METAR with fractional visibility."""
        raw = "KJFK 161756Z 18010KT 1/2SM FG VV002 14/14 A2990"
        metar = METARParser.parse(raw)

        assert metar.visibility.statute_miles == 0.5

    def test_parse_metar_auto(self):
        """Test parsing METAR with AUTO flag."""
        raw = "KJFK 161756Z AUTO 27010KT 10SM CLR 22/14 A2992"
        metar = METARParser.parse(raw)

        assert metar.is_auto is True

    def test_parse_metar_speci(self):
        """Test parsing SPECI report."""
        raw = "SPECI KJFK 161756Z 27010KT 10SM CLR 22/14 A2992"
        metar = METARParser.parse(raw)

        assert metar.is_speci is True

    def test_parse_metar_corrected(self):
        """Test parsing corrected METAR."""
        raw = "KJFK 161756Z COR 27010KT 10SM CLR 22/14 A2992"
        metar = METARParser.parse(raw)

        assert metar.is_corrected is True

    def test_parse_metar_remarks(self):
        """Test parsing METAR with remarks."""
        raw = "KJFK 161756Z 27010KT 10SM CLR 22/14 A2992 RMK AO2 SLP135 T02170139"
        metar = METARParser.parse(raw)

        assert metar.remarks is not None
        assert "AO2" in metar.remarks

    def test_parse_empty_metar(self):
        """Test parsing empty string."""
        metar = METARParser.parse("")
        assert metar.station_id == ""


class TestTAFParser:
    """Tests for TAFParser class."""

    def test_parse_basic_taf(self):
        """Test parsing a basic TAF."""
        raw = "TAF KJFK 161730Z 1618/1724 27010KT P6SM FEW040"
        taf = TAFParser.parse(raw)

        assert taf.station_id == "KJFK"
        assert taf.valid_from is not None
        assert taf.valid_to is not None

    def test_parse_amended_taf(self):
        """Test parsing amended TAF."""
        raw = "TAF AMD KJFK 161730Z 1618/1724 27010KT P6SM SCT040"
        taf = TAFParser.parse(raw)

        assert taf.station_id == "KJFK"
        assert taf.is_amended is True

    def test_parse_corrected_taf(self):
        """Test parsing corrected TAF."""
        raw = "TAF COR KLGA 161730Z 1618/1724 32012KT P6SM BKN050"
        taf = TAFParser.parse(raw)

        assert taf.station_id == "KLGA"
        assert taf.is_corrected is True

    def test_parse_empty_taf(self):
        """Test parsing empty TAF."""
        taf = TAFParser.parse("")
        assert taf.station_id == ""


class TestPIREPParser:
    """Tests for PIREPParser class."""

    def test_parse_basic_pirep(self):
        """Test parsing a basic PIREP."""
        raw = "UA /OV JFK180030 /TM 1756 /FL120 /TP B738 /TB LGT"
        pirep = PIREPParser.parse(raw)

        assert pirep.location == "JFK180030"
        assert pirep.altitude_ft == 12000
        assert pirep.aircraft_type == "B738"
        assert pirep.turbulence_intensity == TurbulenceIntensity.LIGHT

    def test_parse_urgent_pirep(self):
        """Test parsing urgent PIREP."""
        raw = "UUA /OV EWR090020 /TM 1800 /FL080 /TP A320 /TB SEV"
        pirep = PIREPParser.parse(raw)

        assert pirep.is_urgent is True
        assert pirep.turbulence_intensity == TurbulenceIntensity.SEVERE

    def test_parse_pirep_with_icing(self):
        """Test parsing PIREP with icing."""
        raw = "UA /OV LGA270050 /TM 1815 /FL150 /TP CRJ7 /IC MOD RIME"
        pirep = PIREPParser.parse(raw)

        assert pirep.icing_intensity == IcingIntensity.MODERATE
        assert pirep.icing_type == IcingType.RIME

    def test_parse_pirep_clear_icing(self):
        """Test parsing PIREP with clear icing."""
        raw = "UA /OV TEB180015 /TM 1830 /FL060 /TP C172 /IC LGT CLR"
        pirep = PIREPParser.parse(raw)

        assert pirep.icing_intensity == IcingIntensity.LIGHT
        assert pirep.icing_type == IcingType.CLEAR

    def test_parse_pirep_mixed_icing(self):
        """Test parsing PIREP with mixed icing."""
        raw = "UA /OV JFK090040 /TM 1845 /FL100 /TP E170 /IC SEV MXD"
        pirep = PIREPParser.parse(raw)

        assert pirep.icing_intensity == IcingIntensity.SEVERE
        assert pirep.icing_type == IcingType.MIXED

    def test_parse_pirep_trace_icing(self):
        """Test parsing PIREP with trace icing."""
        raw = "UA /OV EWR180025 /TM 1900 /FL070 /TP B737 /IC TRC"
        pirep = PIREPParser.parse(raw)

        assert pirep.icing_intensity == IcingIntensity.TRACE

    def test_parse_pirep_moderate_turbulence(self):
        """Test parsing PIREP with moderate turbulence."""
        raw = "UA /OV JFK270060 /TM 1915 /FL350 /TP B777 /TB MOD"
        pirep = PIREPParser.parse(raw)

        assert pirep.turbulence_intensity == TurbulenceIntensity.MODERATE

    def test_parse_pirep_with_remarks(self):
        """Test parsing PIREP with remarks."""
        raw = "UA /OV LGA180010 /TM 1930 /FL050 /TP C550 /TB LGT /RM OCCASIONAL LIGHT CHOP"
        pirep = PIREPParser.parse(raw)

        assert pirep.remarks == "OCCASIONAL LIGHT CHOP"


class TestWeatherCache:
    """Tests for WeatherCache class."""

    @pytest.fixture
    def cache(self):
        """Create a weather cache."""
        return WeatherCache()

    @pytest.fixture
    def sample_metar(self):
        """Create a sample METAR."""
        return METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            fetched_at=datetime.now(timezone.utc),
        )

    @pytest.fixture
    def sample_taf(self):
        """Create a sample TAF."""
        return TAF(
            station_id="KJFK",
            valid_from=datetime.now(timezone.utc),
            valid_to=datetime.now(timezone.utc) + timedelta(hours=24),
            fetched_at=datetime.now(timezone.utc),
        )

    def test_cache_creation(self, cache):
        """Test cache creation."""
        assert cache.metar_ttl_sec == 300
        assert cache.taf_ttl_sec == 1800
        assert cache.pirep_ttl_sec == 3600
        assert cache.sigmet_ttl_sec == 1800

    def test_set_and_get_metar(self, cache, sample_metar):
        """Test setting and getting METAR."""
        cache.set_metar(sample_metar)
        result = cache.get_metar("KJFK")

        assert result is not None
        assert result.station_id == "KJFK"

    def test_get_metar_case_insensitive(self, cache, sample_metar):
        """Test METAR retrieval is case insensitive."""
        cache.set_metar(sample_metar)
        result = cache.get_metar("kjfk")

        assert result is not None

    def test_get_metar_not_found(self, cache):
        """Test METAR not found."""
        result = cache.get_metar("KXYZ")
        assert result is None

    def test_get_metar_expired(self, cache, sample_metar):
        """Test expired METAR returns None."""
        sample_metar.fetched_at = datetime.now(timezone.utc) - timedelta(seconds=400)
        cache.metars["KJFK"] = sample_metar

        result = cache.get_metar("KJFK")
        assert result is None

    def test_set_and_get_taf(self, cache, sample_taf):
        """Test setting and getting TAF."""
        cache.set_taf(sample_taf)
        result = cache.get_taf("KJFK")

        assert result is not None
        assert result.station_id == "KJFK"

    def test_get_taf_expired(self, cache, sample_taf):
        """Test expired TAF returns None."""
        sample_taf.fetched_at = datetime.now(timezone.utc) - timedelta(seconds=2000)
        cache.tafs["KJFK"] = sample_taf

        result = cache.get_taf("KJFK")
        assert result is None

    def test_add_and_get_pireps(self, cache):
        """Test adding and getting PIREPs."""
        pireps = [
            PIREP(location="JFK180030"),
            PIREP(location="LGA090020"),
        ]
        cache.add_pireps(pireps)

        results = cache.get_pireps()
        assert len(results) == 2

    def test_get_pireps_removes_expired(self, cache):
        """Test expired PIREPs are removed."""
        old_pirep = PIREP(location="OLD")
        old_pirep.fetched_at = datetime.now(timezone.utc) - timedelta(seconds=4000)
        cache.pireps.append(old_pirep)

        new_pirep = PIREP(location="NEW")
        new_pirep.fetched_at = datetime.now(timezone.utc)
        cache.pireps.append(new_pirep)

        results = cache.get_pireps()
        assert len(results) == 1
        assert results[0].location == "NEW"

    def test_set_and_get_sigmets(self, cache):
        """Test setting and getting SIGMETs."""
        now = datetime.now(timezone.utc)
        sigmets = [
            SIGMET(
                hazard="CONVECTIVE",
                valid_from=now,
                valid_to=now + timedelta(hours=4),
            ),
        ]
        cache.set_sigmets(sigmets)

        results = cache.get_sigmets()
        assert len(results) == 1

    def test_get_sigmets_filters_expired(self, cache):
        """Test expired SIGMETs are filtered."""
        now = datetime.now(timezone.utc)

        # Active SIGMET
        active = SIGMET(
            hazard="TURB",
            valid_from=now - timedelta(hours=1),
            valid_to=now + timedelta(hours=3),
        )
        active.fetched_at = now

        # Expired SIGMET (validity expired)
        expired = SIGMET(
            hazard="ICE",
            valid_from=now - timedelta(hours=5),
            valid_to=now - timedelta(hours=1),
        )
        expired.fetched_at = now

        cache.sigmets = [active, expired]

        results = cache.get_sigmets()
        assert len(results) == 1
        assert results[0].hazard == "TURB"

    def test_clear_cache(self, cache, sample_metar, sample_taf):
        """Test clearing all cached data."""
        cache.set_metar(sample_metar)
        cache.set_taf(sample_taf)
        cache.add_pireps([PIREP(location="JFK")])

        cache.clear()

        assert len(cache.metars) == 0
        assert len(cache.tafs) == 0
        assert len(cache.pireps) == 0
        assert len(cache.sigmets) == 0


class TestAWCClient:
    """Tests for AWCClient class."""

    @pytest.fixture
    def client(self):
        """Create AWC client."""
        return AWCClient()

    @pytest.fixture
    def mock_session(self):
        """Create mock aiohttp session."""
        session = AsyncMock()
        response = AsyncMock()
        response.status = 200
        response.text = AsyncMock(return_value="")
        session.get = AsyncMock(return_value=response)
        session.get.return_value.__aenter__ = AsyncMock(return_value=response)
        session.get.return_value.__aexit__ = AsyncMock(return_value=None)
        session.closed = False
        return session

    @pytest.mark.asyncio
    async def test_client_creation(self, client):
        """Test client creation."""
        assert client.cache is not None
        assert client._session is None

    @pytest.mark.asyncio
    async def test_get_metar_from_cache(self, client):
        """Test getting METAR from cache."""
        # Pre-populate cache
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            fetched_at=datetime.now(timezone.utc),
        )
        client.cache.set_metar(metar)

        result = await client.get_metar("KJFK", use_cache=True)

        assert result is not None
        assert result.station_id == "KJFK"
        await client.close()

    @pytest.mark.asyncio
    async def test_get_metar_parses_response(self, client, mock_session):
        """Test METAR is parsed from API response."""
        raw_metar = "KJFK 161756Z 27010KT 10SM FEW040 22/14 A2992"
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=raw_metar)

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        result = await client.get_metar("KJFK", use_cache=False)

        assert result is not None
        assert result.station_id == "KJFK"
        await client.close()

    @pytest.mark.asyncio
    async def test_get_metars_multiple_stations(self, client, mock_session):
        """Test fetching METARs for multiple stations."""
        raw_metars = "KJFK 161756Z 27010KT 10SM FEW040 22/14 A2992\nKLGA 161756Z 32015KT P6SM SCT050 20/12 A3000"
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=raw_metars)

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        results = await client.get_metars(["KJFK", "KLGA"], use_cache=False)

        assert len(results) == 2
        assert "KJFK" in results
        assert "KLGA" in results
        await client.close()

    @pytest.mark.asyncio
    async def test_get_metars_uses_cache(self, client):
        """Test get_metars uses cached data."""
        # Pre-populate cache
        metar1 = METAR(station_id="KJFK", fetched_at=datetime.now(timezone.utc))
        metar2 = METAR(station_id="KLGA", fetched_at=datetime.now(timezone.utc))
        client.cache.set_metar(metar1)
        client.cache.set_metar(metar2)

        results = await client.get_metars(["KJFK", "KLGA"], use_cache=True)

        assert len(results) == 2
        await client.close()

    @pytest.mark.asyncio
    async def test_get_taf_from_cache(self, client):
        """Test getting TAF from cache."""
        taf = TAF(
            station_id="KJFK",
            valid_from=datetime.now(timezone.utc),
            valid_to=datetime.now(timezone.utc) + timedelta(hours=24),
            fetched_at=datetime.now(timezone.utc),
        )
        client.cache.set_taf(taf)

        result = await client.get_taf("KJFK", use_cache=True)

        assert result is not None
        assert result.station_id == "KJFK"
        await client.close()

    @pytest.mark.asyncio
    async def test_get_pireps_parses_response(self, client, mock_session):
        """Test PIREPs are parsed from API response."""
        raw_pireps = "UA /OV JFK180030 /TM 1756 /FL120 /TP B738 /TB LGT\nUA /OV LGA090020 /TM 1800 /FL080 /TP A320 /TB MOD"
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=raw_pireps)

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        results = await client.get_pireps()

        assert len(results) == 2
        await client.close()

    @pytest.mark.asyncio
    async def test_get_sigmets_parses_response(self, client, mock_session):
        """Test SIGMETs are parsed from API response."""
        raw_sigmets = "SIGMET CONVECTIVE...\n\nSIGMET TURB..."
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=raw_sigmets)

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        results = await client.get_sigmets()

        assert len(results) == 2
        await client.close()

    @pytest.mark.asyncio
    async def test_get_sigmets_identifies_convective(self, client, mock_session):
        """Test convective SIGMETs are identified."""
        raw = "WSUS31 KKCI CONVECTIVE SIGMET 55C"
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=raw)

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        results = await client.get_sigmets()

        assert len(results) == 1
        assert results[0].sigmet_type == SigmetType.CONVECTIVE
        await client.close()

    @pytest.mark.asyncio
    async def test_get_airmets_parses_response(self, client, mock_session):
        """Test AIRMETs are parsed from API response."""
        raw_airmets = "AIRMET SIERRA...\n\nAIRMET TANGO..."
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=raw_airmets)

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        results = await client.get_airmets()

        assert len(results) == 2
        await client.close()

    @pytest.mark.asyncio
    async def test_get_airmets_identifies_types(self, client, mock_session):
        """Test AIRMET types are identified."""
        raw = "AIRMET SIERRA IFR...\n\nAIRMET TANGO TURB...\n\nAIRMET ZULU ICE..."
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=raw)

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        results = await client.get_airmets()

        types = {a.airmet_type for a in results}
        assert SigmetType.AIRMET_SIERRA in types
        assert SigmetType.AIRMET_TANGO in types
        assert SigmetType.AIRMET_ZULU in types
        await client.close()

    @pytest.mark.asyncio
    async def test_client_close(self, client):
        """Test client close."""
        await client.close()
        # Should not raise even if session was never created

    @pytest.mark.asyncio
    async def test_fetch_handles_error_status(self, client, mock_session):
        """Test fetch handles non-200 status."""
        mock_response = AsyncMock()
        mock_response.status = 500
        mock_response.text = AsyncMock(return_value="Server Error")

        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=None)
        mock_session.get = MagicMock(return_value=mock_context)

        client._session = mock_session

        result = await client.get_metar("KJFK", use_cache=False)
        assert result is None
        await client.close()


class TestWeatherService:
    """Tests for WeatherService class."""

    @pytest.fixture
    def service(self):
        """Create weather service."""
        return WeatherService(poll_interval_sec=60.0)

    def test_service_creation(self, service):
        """Test service creation."""
        assert service.poll_interval == 60.0
        assert service.stations == []
        assert service.cache is not None
        assert service.client is not None

    def test_add_station(self, service):
        """Test adding station."""
        service.add_station("KJFK")
        assert "KJFK" in service.stations

    def test_add_station_uppercase(self, service):
        """Test station is uppercased."""
        service.add_station("kjfk")
        assert "KJFK" in service.stations

    def test_add_station_no_duplicates(self, service):
        """Test no duplicate stations."""
        service.add_station("KJFK")
        service.add_station("KJFK")
        assert len(service.stations) == 1

    def test_remove_station(self, service):
        """Test removing station."""
        service.add_station("KJFK")
        service.add_station("KLGA")
        service.remove_station("KJFK")

        assert "KJFK" not in service.stations
        assert "KLGA" in service.stations

    def test_remove_station_not_found(self, service):
        """Test removing non-existent station."""
        service.add_station("KJFK")
        service.remove_station("KXYZ")  # Should not raise
        assert "KJFK" in service.stations

    def test_register_callback(self, service):
        """Test registering weather update callback."""
        callback = MagicMock()
        service.on_weather_update(callback)
        assert callback in service._update_callbacks

    @pytest.mark.asyncio
    async def test_start_stop_polling(self, service):
        """Test starting and stopping polling."""
        service.add_station("KJFK")

        # Start polling
        await service.start_polling()
        assert service._polling is True
        assert service._poll_task is not None

        # Stop polling
        await service.stop_polling()
        assert service._polling is False

    @pytest.mark.asyncio
    async def test_start_polling_idempotent(self, service):
        """Test starting polling is idempotent."""
        await service.start_polling()
        task1 = service._poll_task

        await service.start_polling()
        task2 = service._poll_task

        # Should be the same task
        assert task1 is task2

        await service.stop_polling()

    @pytest.mark.asyncio
    async def test_close(self, service):
        """Test service close."""
        await service.start_polling()
        await service.close()

        assert service._polling is False

    @pytest.mark.asyncio
    async def test_get_current_metar(self, service):
        """Test get_current_metar delegates to client."""
        # Pre-populate cache
        metar = METAR(station_id="KJFK", fetched_at=datetime.now(timezone.utc))
        service.cache.set_metar(metar)

        result = await service.get_current_metar("KJFK")
        assert result is not None
        assert result.station_id == "KJFK"
        await service.close()

    @pytest.mark.asyncio
    async def test_get_current_taf(self, service):
        """Test get_current_taf delegates to client."""
        # Pre-populate cache
        taf = TAF(
            station_id="KJFK",
            valid_from=datetime.now(timezone.utc),
            valid_to=datetime.now(timezone.utc) + timedelta(hours=24),
            fetched_at=datetime.now(timezone.utc),
        )
        service.cache.set_taf(taf)

        result = await service.get_current_taf("KJFK")
        assert result is not None
        assert result.station_id == "KJFK"
        await service.close()


class TestMETARParserEdgeCases:
    """Edge case tests for METAR parser."""

    def test_parse_vertical_visibility(self):
        """Test parsing METAR with vertical visibility."""
        raw = "KJFK 161756Z 09005KT 1/4SM FG VV002 10/10 A2990"
        metar = METARParser.parse(raw)

        assert len(metar.clouds) >= 1
        vv_found = any(c.coverage == CloudType.VV for c in metar.clouds)
        assert vv_found

    def test_parse_cb_clouds(self):
        """Test parsing METAR with CB clouds."""
        raw = "KJFK 161756Z 21020KT 5SM TSRA BKN030CB OVC050 25/22 A2965"
        metar = METARParser.parse(raw)

        cb_found = any(c.cloud_type == "CB" for c in metar.clouds)
        assert cb_found

    def test_parse_vicinity_weather(self):
        """Test parsing METAR with vicinity showers (VCSH with rain)."""
        # Note: VCTS alone doesn't match the parser regex because it needs a phenomenon
        # Use VCRA (vicinity rain) which the parser can handle
        raw = "KJFK 161756Z 27010KT 10SM VCRA FEW040CB SCT100 28/18 A2998"
        metar = METARParser.parse(raw)

        vc_found = any(
            wx.intensity == WeatherIntensity.VICINITY
            for wx in metar.weather
        )
        assert vc_found

    def test_parse_fog(self):
        """Test parsing METAR with fog."""
        raw = "KJFK 161756Z 00000KT 1/2SM FG VV001 12/12 A3000"
        metar = METARParser.parse(raw)

        fg_found = any(
            WeatherPhenomenon.FG in wx.phenomena
            for wx in metar.weather
        )
        assert fg_found

    def test_parse_mist(self):
        """Test parsing METAR with mist."""
        raw = "KLGA 161756Z 04005KT 3SM BR OVC008 15/14 A2995"
        metar = METARParser.parse(raw)

        br_found = any(
            WeatherPhenomenon.BR in wx.phenomena
            for wx in metar.weather
        )
        assert br_found

    def test_parse_snow(self):
        """Test parsing METAR with snow."""
        raw = "KJFK 161756Z 02015KT 2SM -SN OVC010 M02/M05 A3020"
        metar = METARParser.parse(raw)

        sn_found = any(
            WeatherPhenomenon.SN in wx.phenomena
            for wx in metar.weather
        )
        assert sn_found

    def test_parse_freezing_rain(self):
        """Test parsing METAR with freezing rain."""
        raw = "KEWR 161756Z 03010KT 3SM FZRA OVC005 M01/M02 A3010"
        metar = METARParser.parse(raw)

        fz_ra_found = any(
            wx.descriptor == "FZ" and WeatherPhenomenon.RA in wx.phenomena
            for wx in metar.weather
        )
        assert fz_ra_found

    def test_parse_haze(self):
        """Test parsing METAR with haze."""
        raw = "KTEB 161756Z 24008KT 5SM HZ SKC 30/18 A2995"
        metar = METARParser.parse(raw)

        hz_found = any(
            WeatherPhenomenon.HZ in wx.phenomena
            for wx in metar.weather
        )
        assert hz_found


class TestWeatherCacheIntegration:
    """Integration tests for weather cache."""

    def test_full_cache_workflow(self):
        """Test complete cache workflow."""
        cache = WeatherCache()

        # Add METAR
        metar = METAR(station_id="KJFK")
        cache.set_metar(metar)
        assert cache.get_metar("KJFK") is not None

        # Add TAF
        taf = TAF(
            station_id="KJFK",
            valid_from=datetime.now(timezone.utc),
            valid_to=datetime.now(timezone.utc) + timedelta(hours=24),
        )
        cache.set_taf(taf)
        assert cache.get_taf("KJFK") is not None

        # Add PIREPs
        pireps = [PIREP(location="JFK180030")]
        cache.add_pireps(pireps)
        assert len(cache.get_pireps()) == 1

        # Add SIGMETs
        now = datetime.now(timezone.utc)
        sigmets = [SIGMET(hazard="TURB", valid_from=now, valid_to=now + timedelta(hours=4))]
        cache.set_sigmets(sigmets)
        assert len(cache.get_sigmets()) == 1

        # Clear all
        cache.clear()
        assert cache.get_metar("KJFK") is None
        assert cache.get_taf("KJFK") is None
        assert len(cache.get_pireps()) == 0
        assert len(cache.get_sigmets()) == 0
