"""
Test suite for the Log Ingestion Microservice
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from main import app, get_db, Base
import json

# Test database setup
SQLITE_DATABASE_URL = "sqlite:///./test_logs.db"
engine = create_engine(SQLITE_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)

def test_health_check():
    """Test the health check endpoint"""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_log_ingestion_standard_format():
    """Test log ingestion with standard format"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "user-service",
            "level": "ERROR",
            "message": "Failed to authenticate user",
            "user_id": "12345"
        }
    }
    
    response = client.post("/logs", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "success"
    assert "log_id" in result
    assert result["normalized_data"]["service_name"] == "user-service"
    assert result["normalized_data"]["log_level"] == "ERROR"

def test_log_ingestion_elk_format():
    """Test log ingestion with ELK stack format"""
    log_data = {
        "data": {
            "@timestamp": "2024-01-15T10:30:00.000Z",
            "source": "payment-service",
            "severity": "WARN",
            "msg": "High response time detected",
            "response_time": 5000
        }
    }
    
    response = client.post("/logs", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["normalized_data"]["service_name"] == "payment-service"
    assert result["normalized_data"]["log_level"] == "WARNING"

def test_log_ingestion_unix_timestamp():
    """Test log ingestion with Unix timestamp"""
    log_data = {
        "data": {
            "time": 1705315800,
            "app": "notification-service",
            "priority": "INFO",
            "text": "Email sent successfully"
        }
    }
    
    response = client.post("/logs", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["normalized_data"]["service_name"] == "notification-service"
    assert result["normalized_data"]["log_level"] == "INFO"

def test_log_ingestion_minimal_data():
    """Test log ingestion with minimal data"""
    log_data = {
        "data": {
            "some_field": "some_value"
        }
    }
    
    response = client.post("/logs", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["normalized_data"]["service_name"] == "unknown_service"
    assert result["normalized_data"]["log_level"] == "INFO"

def test_stats_endpoint():
    """Test the stats endpoint"""
    # First, add some test logs
    test_logs = [
        {
            "data": {
                "service": "service-a",
                "level": "ERROR",
                "message": "Error 1"
            }
        },
        {
            "data": {
                "service": "service-a",
                "level": "ERROR",
                "message": "Error 2"
            }
        },
        {
            "data": {
                "service": "service-a",
                "level": "WARNING",
                "message": "Warning 1"
            }
        },
        {
            "data": {
                "service": "service-b",
                "level": "INFO",
                "message": "Info 1"
            }
        }
    ]
    
    for log_data in test_logs:
        client.post("/logs", json=log_data)
    
    # Test stats endpoint
    response = client.get("/stats")
    assert response.status_code == 200
    
    result = response.json()
    assert "stats" in result
    assert "total_services" in result
    
    # Find service-a stats
    service_a_stats = next((s for s in result["stats"] if s["service_name"] == "service-a"), None)
    assert service_a_stats is not None
    assert service_a_stats["error_count"] >= 2
    assert service_a_stats["warning_count"] >= 1

def test_get_logs_by_service():
    """Test getting logs by service name"""
    # Add a test log
    log_data = {
        "data": {
            "service": "test-service",
            "level": "INFO",
            "message": "Test message"
        }
    }
    client.post("/logs", json=log_data)
    
    # Get logs for the service
    response = client.get("/logs/test-service")
    assert response.status_code == 200
    
    result = response.json()
    assert result["service_name"] == "test-service"
    assert "logs" in result
    assert len(result["logs"]) > 0

def test_get_logs_by_service_with_filter():
    """Test getting logs by service with log level filter"""
    response = client.get("/logs/service-a?log_level=ERROR")
    assert response.status_code == 200
    
    result = response.json()
    assert result["service_name"] == "service-a"

def test_source_type_filtering_with_matching_type():
    """Test log ingestion with source_type filter - matching case"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "filtered-service",
            "level": "INFO",
            "message": "Test message",
            "source_type": "application"
        }
    }
    
    response = client.post("/logs?source_type=application", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "success"
    assert "log_id" in result
    assert result["normalized_data"]["service_name"] == "filtered-service"

def test_source_type_filtering_with_non_matching_type():
    """Test log ingestion with source_type filter - non-matching case"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "filtered-service",
            "level": "INFO",
            "message": "Test message",
            "source_type": "system"
        }
    }
    
    response = client.post("/logs?source_type=application", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "filtered"
    assert result["filter"] == "application"
    assert result["detected_source_type"] == "system"
    assert "log_id" not in result

def test_source_type_filtering_no_source_type_in_log():
    """Test log ingestion with source_type filter when log has no source_type"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "filtered-service",
            "level": "INFO",
            "message": "Test message"
        }
    }
    
    response = client.post("/logs?source_type=application", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "filtered"
    assert result["filter"] == "application"
    assert result["detected_source_type"] is None

def test_source_type_filtering_no_filter():
    """Test log ingestion without source_type filter"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "unfiltered-service",
            "level": "INFO",
            "message": "Test message",
            "source_type": "system"
        }
    }
    
    response = client.post("/logs", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "success"
    assert "log_id" in result
    assert result["normalized_data"]["service_name"] == "unfiltered-service"

def test_source_type_extraction_from_different_fields():
    """Test source type extraction from various field names"""
    test_cases = [
        {"source_type": "application"},
        {"type": "system"},
        {"log_type": "audit"},
        {"format": "json"},
        {"source_format": "syslog"},
        {"kind": "event"}
    ]
    
    for i, log_fields in enumerate(test_cases):
        expected_type = list(log_fields.values())[0]
        log_data = {
            "data": {
                "timestamp": "2024-01-15T10:30:00Z",
                "service": f"test-service-{i}",
                "level": "INFO",
                "message": f"Test message {i}",
                **log_fields
            }
        }
        
        # Test with matching filter
        response = client.post(f"/logs?source_type={expected_type}", json=log_data)
        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"
        
        # Test with non-matching filter
        response = client.post("/logs?source_type=nonmatching", json=log_data)
        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "filtered"
        assert result["detected_source_type"] == expected_type

def test_source_type_case_insensitive():
    """Test that source_type filtering is case insensitive"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "case-test-service",
            "level": "INFO",
            "message": "Test message",
            "source_type": "APPLICATION"
        }
    }
    
    # Test with lowercase filter
    response = client.post("/logs?source_type=application", json=log_data)
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "success"
    
    # Test with uppercase filter
    response = client.post("/logs?source_type=APPLICATION", json=log_data)
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "success"

def test_source_type_filtering_with_empty_string():
    """Test source_type filtering with empty string values"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "empty-test-service",
            "level": "INFO",
            "message": "Test message",
            "source_type": ""
        }
    }
    
    response = client.post("/logs?source_type=application", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "filtered"
    assert result["detected_source_type"] is None

def test_source_type_filtering_multiple_source_fields():
    """Test source_type extraction when multiple source type fields are present"""
    log_data = {
        "data": {
            "timestamp": "2024-01-15T10:30:00Z",
            "service": "multi-field-service",
            "level": "INFO",
            "message": "Test message",
            "source_type": "application",  # This should take precedence
            "type": "system",
            "log_type": "audit"
        }
    }
    
    response = client.post("/logs?source_type=application", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "success"
    
    # Test that it doesn't match other fields when source_type is present
    response = client.post("/logs?source_type=system", json=log_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "filtered"
    assert result["detected_source_type"] == "application"

# Retention Policy Tests

def test_get_retention_policies():
    """Test getting current retention policies"""
    response = client.get("/retention/policies")
    assert response.status_code == 200
    
    result = response.json()
    assert "policies" in result
    assert "total_policies" in result
    assert result["total_policies"] > 0

def test_add_retention_policy():
    """Test adding a new retention policy"""
    policy_data = {
        "log_level": "ERROR",
        "service_name": "test-service",
        "retention_days": 120
    }
    
    response = client.post("/retention/policies", json=policy_data)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "success"
    assert result["policy"]["log_level"] == "ERROR"
    assert result["policy"]["service_name"] == "test-service"
    assert result["policy"]["retention_days"] == 120

def test_add_duplicate_retention_policy():
    """Test adding a duplicate retention policy should fail"""
    policy_data = {
        "log_level": "ERROR",
        "service_name": "unique-test-service",
        "retention_days": 90
    }
    
    # First addition should succeed
    response = client.post("/retention/policies", json=policy_data)
    assert response.status_code == 200
    
    # Second addition should fail with 409
    response = client.post("/retention/policies", json=policy_data)
    assert response.status_code == 409

def test_add_invalid_retention_policy():
    """Test adding retention policy with invalid log level"""
    policy_data = {
        "log_level": "INVALID",
        "service_name": "test-service",
        "retention_days": 30
    }
    
    response = client.post("/retention/policies", json=policy_data)
    assert response.status_code == 400

def test_update_retention_policy():
    """Test updating an existing retention policy"""
    # First add a policy
    policy_data = {
        "log_level": "WARNING",
        "service_name": "update-test-service",
        "retention_days": 30
    }
    client.post("/retention/policies", json=policy_data)
    
    # Update the policy
    updated_policy = {
        "log_level": "WARNING",
        "service_name": "update-test-service",
        "retention_days": 45
    }
    
    response = client.put("/retention/policies", json=updated_policy)
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "success"
    assert result["policy"]["retention_days"] == 45

def test_update_nonexistent_retention_policy():
    """Test updating a non-existent retention policy"""
    policy_data = {
        "log_level": "DEBUG",
        "service_name": "nonexistent-service",
        "retention_days": 30
    }
    
    response = client.put("/retention/policies", json=policy_data)
    assert response.status_code == 404

def test_delete_retention_policy():
    """Test deleting a retention policy"""
    # First add a policy
    policy_data = {
        "log_level": "INFO",
        "service_name": "delete-test-service",
        "retention_days": 30
    }
    client.post("/retention/policies", json=policy_data)
    
    # Delete the policy
    response = client.delete("/retention/policies?log_level=INFO&service_name=delete-test-service")
    assert response.status_code == 200
    
    result = response.json()
    assert result["status"] == "success"

def test_delete_nonexistent_retention_policy():
    """Test deleting a non-existent retention policy"""
    response = client.delete("/retention/policies?log_level=TRACE&service_name=nonexistent-service")
    assert response.status_code == 404

def test_preview_cleanup():
    """Test previewing retention cleanup"""
    response = client.get("/retention/preview")
    assert response.status_code == 200
    
    result = response.json()
    assert "total_logs_to_delete" in result
    assert "preview_results" in result
    assert "current_total_logs" in result

def test_manual_cleanup():
    """Test manual retention cleanup"""
    response = client.post("/retention/cleanup")
    assert response.status_code == 200
    
    result = response.json()
    assert "total_logs_before" in result
    assert "total_logs_after" in result
    assert "logs_deleted" in result
    assert "cleanup_duration_seconds" in result
    assert "policies_applied" in result

if __name__ == "__main__":
    pytest.main([__file__])