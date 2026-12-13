
from app.services.monitoring_service import MonitoringService


def test_successful_and_failed_requests_are_counted():
    service = MonitoringService()

    service.record_request("GET", "/api/health", 200, 10)
    service.record_request("POST", "/api/auth/login", 401, 20)
    service.record_request("GET", "/api/missing", 404, 5)
    service.record_request("POST", "/api/mri/upload", 413, 15)
    service.record_request("GET", "/api/error", 500, 30)

    metrics = service.get_metrics()

    assert metrics["total_requests"] == 5
    assert metrics["successful_requests"] == 1
    assert metrics["failed_requests"] == 4


def test_query_parameters_are_not_stored():
    service = MonitoringService()

    service.record_error(
        message="Test error",
        path="/api/patients?token=secret",
        method="GET",
        status_code=500,
    )

    errors = service.get_errors()

    assert len(errors) == 1
    assert errors[0]["path"] == "/api/patients"


def test_inference_requests_are_counted():
    service = MonitoringService()

    service.record_request(
        "POST",
        "/api/ai/inference/attention-unet/123",
        200,
        100,
    )

    metrics = service.get_metrics()

    assert metrics["inference_requests"] == 1


def test_invalid_duration_does_not_break_monitoring():
    service = MonitoringService()

    service.record_request(
        "GET",
        "/api/health",
        200,
        float("nan"),
    )

    metrics = service.get_metrics()

    assert metrics["total_requests"] == 1
    assert metrics["average_duration_ms"] == 0.0


def test_error_history_is_limited():
    service = MonitoringService(max_errors=2)

    for index in range(5):
        service.record_error(
            message=f"Error {index}",
            status_code=500,
        )

    errors = service.get_errors()

    assert len(errors) == 2
    assert errors[0]["message"] == "Error 4"


def test_reset_clears_metrics_and_errors():
    service = MonitoringService()

    service.record_request(
        "GET",
        "/api/health",
        500,
        10,
    )

    service.reset()

    metrics = service.get_metrics()

    assert metrics["total_requests"] == 0
    assert metrics["failed_requests"] == 0
    assert metrics["error_count"] == 0
