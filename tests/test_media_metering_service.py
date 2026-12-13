from media_metering_service import MediaUsage, UsageSummary, meter_delivery


def test_only_completed_processing_is_billed_to_the_creator() -> None:
    events = [
        MediaUsage("creator_17", "asset_42", "job_9", 5_242_880, True),
        MediaUsage("creator_17", "asset_43", "job_10", 2_097_152, False),
    ]

    assert meter_delivery(events) == [UsageSummary("creator_17", 1, 5_242_880)]
