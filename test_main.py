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

if __name__ == "__main__":
    pytest.main([__file__])