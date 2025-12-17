"""Tests for heterodyne (radio interference) feature."""

import pytest

from atcsim.comms import (
    ChannelState,
    RadioChannel,
    RadioManager,
    Transmission,
    TransmissionPriority,
    TransmissionResult,
    TransmissionState,
    TransmissionType,
    create_transmission,
)


class TestTransmissionGarbled:
    """Tests for transmission GARBLED state."""

    def test_garbled_state_exists(self):
        """GARBLED state should be in TransmissionState enum."""
        assert hasattr(TransmissionState, "GARBLED")
        assert TransmissionState.GARBLED is not None

    def test_mark_garbled(self):
        """Transmission can be marked as garbled."""
        transmission = create_transmission(
            sender="AAL123",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, American 123, ready for departure",
            transmission_type=TransmissionType.REQUEST,
        )

        transmission.mark_garbled("other_transmission_id")

        assert transmission.state == TransmissionState.GARBLED
        assert "other_transmission_id" in transmission.garbled_by
        assert transmission.is_garbled

    def test_mark_garbled_multiple(self):
        """Transmission can be garbled by multiple others."""
        transmission = create_transmission(
            sender="AAL123",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, American 123",
        )

        transmission.mark_garbled("tx_1")
        transmission.mark_garbled("tx_2")
        transmission.mark_garbled("tx_1")  # Duplicate should not add

        assert len(transmission.garbled_by) == 2
        assert "tx_1" in transmission.garbled_by
        assert "tx_2" in transmission.garbled_by

    def test_garbled_result_factory(self):
        """TransmissionResult.garbled_result creates correct result."""
        transmission = create_transmission(
            sender="AAL123",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, American 123",
        )

        result = TransmissionResult.garbled_result(
            transmission, ["tx_1", "tx_2"]
        )

        assert not result.success
        assert result.state == TransmissionState.GARBLED
        assert "tx_1" in result.error
        assert "tx_2" in result.error


class TestChannelHeterodyne:
    """Tests for channel HETERODYNE state and force_transmission."""

    def test_heterodyne_state_exists(self):
        """HETERODYNE state should be in ChannelState enum."""
        assert hasattr(ChannelState, "HETERODYNE")
        assert ChannelState.HETERODYNE is not None

    def test_force_transmission_on_clear_channel(self):
        """Force transmission on clear channel starts normally."""
        channel = RadioChannel("119.100", "Tower")

        transmission = create_transmission(
            sender="AAL123",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, American 123",
        )

        result = channel.force_transmission(transmission)

        assert result.success
        assert result.state == TransmissionState.TRANSMITTING
        assert channel.state == ChannelState.BUSY
        assert channel.current_transmitter == "AAL123"
        assert len(channel.active_transmitters) == 1

    def test_force_transmission_creates_heterodyne(self):
        """Force transmission on busy channel creates heterodyne."""
        channel = RadioChannel("119.100", "Tower")

        # First transmission - normal
        tx1 = create_transmission(
            sender="AAL123",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, American 123",
        )
        channel.force_transmission(tx1)
        assert channel.state == ChannelState.BUSY

        # Second transmission - creates heterodyne
        tx2 = create_transmission(
            sender="UAL456",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, United 456",
        )
        result = channel.force_transmission(tx2)

        assert not result.success  # Garbled is not "success"
        assert result.state == TransmissionState.GARBLED
        assert channel.state == ChannelState.HETERODYNE
        assert channel.is_heterodyne
        assert len(channel.active_transmitters) == 2

        # Both should be marked as garbled
        assert tx1.is_garbled
        assert tx2.is_garbled
        assert tx1.id in tx2.garbled_by
        assert tx2.id in tx1.garbled_by

    def test_force_transmission_triple_heterodyne(self):
        """Three simultaneous transmissions all garbled."""
        channel = RadioChannel("119.100", "Tower")

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )
        tx3 = create_transmission(
            sender="DAL789", recipient="JFK_TWR", frequency="119.100", content="C"
        )

        channel.force_transmission(tx1)
        channel.force_transmission(tx2)
        channel.force_transmission(tx3)

        assert channel.state == ChannelState.HETERODYNE
        assert len(channel.active_transmitters) == 3

        # All should be garbled by all others
        for tx in [tx1, tx2, tx3]:
            assert tx.is_garbled
            assert len(tx.garbled_by) == 2

    def test_heterodyne_callback_called(self):
        """Heterodyne callback is called when heterodyne occurs."""
        channel = RadioChannel("119.100", "Tower")

        callback_data = []

        def on_heterodyne(transmissions):
            callback_data.append(transmissions)

        channel.on_heterodyne(on_heterodyne)

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )

        channel.force_transmission(tx1)
        channel.force_transmission(tx2)

        assert len(callback_data) == 1
        assert len(callback_data[0]) == 2

    def test_end_transmission_by_id(self):
        """Can end specific transmission in heterodyne."""
        channel = RadioChannel("119.100", "Tower")

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )

        channel.force_transmission(tx1)
        channel.force_transmission(tx2)
        assert channel.state == ChannelState.HETERODYNE

        # End first transmission
        ended = channel.end_transmission_by_id(tx1.id)
        assert ended is tx1
        assert channel.state == ChannelState.BUSY  # Back to single transmitter
        assert len(channel.active_transmitters) == 1
        assert channel.current_transmitter == "UAL456"

        # End second transmission
        ended = channel.end_transmission_by_id(tx2.id)
        assert ended is tx2
        assert channel.state == ChannelState.CLEAR
        assert len(channel.active_transmitters) == 0

    def test_end_transmission_with_heterodyne(self):
        """Regular end_transmission works with heterodyne."""
        channel = RadioChannel("119.100", "Tower")

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )

        channel.force_transmission(tx1)
        channel.force_transmission(tx2)

        # End current transmission (first one)
        ended = channel.end_transmission()
        assert ended is tx1
        assert channel.state == ChannelState.BUSY

        ended = channel.end_transmission()
        assert ended is tx2
        assert channel.state == ChannelState.CLEAR

    def test_heterodyne_count_statistics(self):
        """Heterodyne count is tracked in statistics."""
        channel = RadioChannel("119.100", "Tower")

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )

        channel.force_transmission(tx1)
        channel.force_transmission(tx2)

        stats = channel.get_statistics()
        assert stats["heterodyne_count"] == 1
        assert stats["active_transmitters"] == 2


class TestRadioManagerHeterodyne:
    """Tests for RadioManager heterodyne handling."""

    def test_force_transmit(self):
        """RadioManager.force_transmit creates heterodyne."""
        manager = RadioManager()
        manager.add_channel("119.100", "Tower")

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )

        result1 = manager.force_transmit(tx1)
        assert result1.success

        result2 = manager.force_transmit(tx2)
        assert not result2.success  # Garbled
        assert result2.state == TransmissionState.GARBLED

        channel = manager.get_channel("119.100")
        assert channel.state == ChannelState.HETERODYNE

    def test_heterodyne_callback(self):
        """Manager heterodyne callback is called."""
        manager = RadioManager()
        manager.add_channel("119.100", "Tower")

        callback_data = []

        def on_heterodyne(frequency, transmissions):
            callback_data.append((frequency, transmissions))

        manager.on_heterodyne(on_heterodyne)

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )

        manager.force_transmit(tx1)
        manager.force_transmit(tx2)

        assert len(callback_data) == 1
        assert callback_data[0][0] == "119.100"
        assert len(callback_data[0][1]) == 2

    def test_heterodyne_statistics(self):
        """Manager tracks heterodyne in statistics."""
        manager = RadioManager()
        manager.add_channel("119.100", "Tower")

        tx1 = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )
        tx2 = create_transmission(
            sender="UAL456", recipient="JFK_TWR", frequency="119.100", content="B"
        )

        manager.force_transmit(tx1)
        manager.force_transmit(tx2)

        stats = manager.get_statistics()
        assert stats["total_heterodyne"] == 1
        assert stats["total_transmissions"] == 2

    def test_force_transmit_auto_creates_channel(self):
        """force_transmit creates channel if needed."""
        manager = RadioManager()

        tx = create_transmission(
            sender="AAL123", recipient="JFK_TWR", frequency="119.100", content="A"
        )

        result = manager.force_transmit(tx)
        assert result.success

        assert "119.100" in manager.channels


class TestHeterodyneScenario:
    """Integration tests for heterodyne scenarios."""

    def test_atc_detects_two_aircraft_calling(self):
        """Simulate ATC detecting heterodyne and responding."""
        manager = RadioManager()
        channel = manager.add_channel("119.100", "JFK Tower")

        # Track what ATC "hears"
        heterodyne_events = []

        def atc_heterodyne_handler(frequency, transmissions):
            heterodyne_events.append({
                "frequency": frequency,
                "callers": [t.sender for t in transmissions],
            })

        manager.on_heterodyne(atc_heterodyne_handler)

        # Two pilots key up simultaneously
        tx1 = create_transmission(
            sender="AAL123",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, American 123, ready for departure runway 31L",
            transmission_type=TransmissionType.REQUEST,
        )
        tx2 = create_transmission(
            sender="UAL456",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, United 456, ready for departure runway 31L",
            transmission_type=TransmissionType.REQUEST,
        )

        manager.force_transmit(tx1)
        manager.force_transmit(tx2)

        # ATC detected the heterodyne
        assert len(heterodyne_events) == 1
        assert set(heterodyne_events[0]["callers"]) == {"AAL123", "UAL456"}

        # Both transmissions are garbled - ATC couldn't hear either clearly
        assert tx1.is_garbled
        assert tx2.is_garbled

        # End both transmissions
        channel.end_transmission()
        channel.end_transmission()

        assert channel.state == ChannelState.CLEAR

        # ATC would now say "Two aircraft calling, say again one at a time"
        atc_response = create_transmission(
            sender="JFK_TWR",
            recipient="ALL",
            frequency="119.100",
            content="Two aircraft calling, say again one at a time",
            transmission_type=TransmissionType.CORRECTION,
        )
        manager.force_transmit(atc_response)

        # ATC finishes their transmission
        channel.end_transmission()
        assert channel.state == ChannelState.CLEAR

        # Pilots would then re-call one at a time
        # First pilot (American) calls again
        tx1_retry = create_transmission(
            sender="AAL123",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, American 123, ready for departure runway 31L",
        )
        result1 = manager.force_transmit(tx1_retry)
        assert result1.success  # This time it goes through
        assert not tx1_retry.is_garbled

    def test_poor_radio_discipline_scenario(self):
        """Simulate poor radio discipline with multiple heterodynes."""
        manager = RadioManager()
        manager.add_channel("119.100", "Tower")

        # Track heterodyne count
        heterodyne_count = [0]

        def count_heterodyne(freq, txns):
            heterodyne_count[0] += 1

        manager.on_heterodyne(count_heterodyne)

        # Multiple aircraft all trying to call at once
        aircraft = ["AAL123", "UAL456", "DAL789", "SWA111"]
        transmissions = []

        for callsign in aircraft[:2]:  # First two step on each other
            tx = create_transmission(
                sender=callsign,
                recipient="JFK_TWR",
                frequency="119.100",
                content=f"Tower, {callsign}",
            )
            manager.force_transmit(tx)
            transmissions.append(tx)

        # Heterodyne detected
        assert heterodyne_count[0] == 1

        # End all transmissions
        channel = manager.get_channel("119.100")
        while channel.state != ChannelState.CLEAR:
            channel.end_transmission()

        # Third aircraft calls alone (no heterodyne)
        tx3 = create_transmission(
            sender="DAL789",
            recipient="JFK_TWR",
            frequency="119.100",
            content="Tower, Delta 789",
        )
        result = manager.force_transmit(tx3)
        assert result.success
        assert not tx3.is_garbled

        # Still only 1 heterodyne event total
        assert heterodyne_count[0] == 1
