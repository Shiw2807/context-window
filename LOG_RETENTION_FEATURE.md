# Log Retention Policy Feature

## Overview

The Log Retention Policy feature provides automated log lifecycle management for the Log Ingestion Microservice. It allows administrators to define configurable retention rules based on log levels and services, with automatic cleanup capabilities to manage storage efficiently.

## Key Features

### 🔄 **Automatic Log Cleanup**
- Background task runs every hour to clean up old logs
- Configurable retention periods by log level and service
- Efficient batch deletion with detailed statistics

### 📋 **Flexible Policy Management**
- Service-specific and global retention policies
- Log level-based retention rules
- Wildcard support for applying policies across all services

### 🔍 **Preview and Control**
- Preview cleanup operations before execution
- Manual cleanup triggers
- Detailed cleanup statistics and reporting

### ⚡ **Production Ready**
- Automatic startup/shutdown lifecycle management
- Comprehensive error handling and logging
- Database transaction safety

## Default Retention Policies

The service comes with sensible default retention policies:

| Log Level | Service | Retention Period |
|-----------|---------|------------------|
| ERROR     | *       | 90 days          |
| WARNING   | *       | 60 days          |
| INFO      | *       | 30 days          |
| DEBUG     | *       | 7 days           |
| TRACE     | *       | 3 days           |

## API Endpoints

### Policy Management

#### `GET /retention/policies`
Get all current retention policies.

**Response:**
```json
{
  "policies": [
    {
      "log_level": "ERROR",
      "service_name": "*",
      "retention_days": 90
    }
  ],
  "total_policies": 5
}
```

#### `POST /retention/policies`
Add a new retention policy.

**Request Body:**
```json
{
  "log_level": "ERROR",
  "service_name": "payment-service",
  "retention_days": 120
}
```

**Response:**
```json
{
  "status": "success",
  "message": "Retention policy added successfully",
  "policy": {
    "log_level": "ERROR",
    "service_name": "payment-service",
    "retention_days": 120
  }
}
```

#### `PUT /retention/policies`
Update an existing retention policy.

**Request Body:**
```json
{
  "log_level": "ERROR",
  "service_name": "payment-service",
  "retention_days": 150
}
```

#### `DELETE /retention/policies`
Delete a retention policy.

**Query Parameters:**
- `log_level`: Log level of the policy to delete
- `service_name`: Service name of the policy to delete

**Example:**
```
DELETE /retention/policies?log_level=ERROR&service_name=payment-service
```

### Cleanup Operations

#### `GET /retention/preview`
Preview what logs would be deleted without actually deleting them.

**Response:**
```json
{
  "total_logs_to_delete": 1250,
  "current_total_logs": 5000,
  "preview_results": [
    {
      "retention_days": 7,
      "policies": [
        {
          "log_level": "DEBUG",
          "service_name": "*",
          "retention_days": 7
        }
      ],
      "logs_to_delete": 500,
      "cutoff_date": "2024-01-08T10:30:00"
    }
  ]
}
```

#### `POST /retention/cleanup`
Manually trigger retention policy cleanup.

**Response:**
```json
{
  "total_logs_before": 5000,
  "total_logs_after": 3750,
  "logs_deleted": 1250,
  "cleanup_duration_seconds": 2.45,
  "policies_applied": [
    {
      "retention_days": 7,
      "policies": [...],
      "logs_deleted": 500,
      "cutoff_date": "2024-01-08T10:30:00"
    }
  ]
}
```

## Policy Rules and Precedence

### Policy Matching
1. **Exact Match**: Service-specific policies take precedence over wildcard policies
2. **Log Level Match**: Exact log level match takes precedence over wildcard (`*`)
3. **Wildcard Support**: Use `*` for service_name or log_level to apply to all

### Example Policy Precedence
```
1. log_level="ERROR", service_name="payment-service" (most specific)
2. log_level="ERROR", service_name="*" 
3. log_level="*", service_name="payment-service"
4. log_level="*", service_name="*" (least specific)
```

## Configuration

### Valid Log Levels
- `ERROR` - Critical errors and failures
- `WARNING` - Warning conditions
- `INFO` - Informational messages
- `DEBUG` - Debug-level messages
- `TRACE` - Detailed trace information
- `*` - All log levels (wildcard)

### Retention Period Limits
- **Minimum**: 1 day
- **Maximum**: 3650 days (10 years)

## Usage Examples

### Adding Service-Specific Policies

```bash
# Keep payment service errors for 6 months
curl -X POST "http://localhost:8000/retention/policies" \
  -H "Content-Type: application/json" \
  -d '{
    "log_level": "ERROR",
    "service_name": "payment-service",
    "retention_days": 180
  }'

# Keep all debug logs for only 1 day
curl -X POST "http://localhost:8000/retention/policies" \
  -H "Content-Type: application/json" \
  -d '{
    "log_level": "DEBUG",
    "service_name": "*",
    "retention_days": 1
  }'
```

### Preview Cleanup Impact

```bash
# See what would be deleted
curl "http://localhost:8000/retention/preview"
```

### Manual Cleanup

```bash
# Trigger immediate cleanup
curl -X POST "http://localhost:8000/retention/cleanup"
```

## Automatic Background Cleanup

The service automatically runs cleanup operations:

- **Frequency**: Every hour
- **Startup**: Automatic background task initialization
- **Shutdown**: Graceful task cancellation
- **Logging**: Detailed cleanup statistics in service logs

## Integration with Existing Features

### Seamless Operation
- **No Impact on Ingestion**: Cleanup runs independently of log ingestion
- **Database Safety**: All operations use proper transactions
- **Performance**: Efficient batch operations minimize impact
- **Monitoring**: Comprehensive logging for operational visibility

### Health Check Integration
The retention system status is included in service health monitoring and doesn't affect the main health check endpoint.

## Production Considerations

### Storage Management
- Monitor disk usage trends after implementing retention policies
- Adjust retention periods based on compliance requirements
- Consider backup strategies for critical logs before cleanup

### Performance Impact
- Cleanup operations are designed to be non-blocking
- Large deletions are batched for efficiency
- Database indexes on timestamp and service fields optimize cleanup queries

### Monitoring and Alerting
- Monitor cleanup statistics in service logs
- Set up alerts for cleanup failures
- Track storage savings and retention effectiveness

## Error Handling

### Robust Error Management
- **Policy Conflicts**: Duplicate policy detection and prevention
- **Invalid Data**: Comprehensive validation of retention parameters
- **Database Errors**: Transaction rollback and error reporting
- **Background Task Failures**: Automatic retry and error logging

### Common Error Scenarios
1. **Duplicate Policy**: HTTP 409 when adding existing policy combination
2. **Invalid Log Level**: HTTP 400 for unsupported log levels
3. **Policy Not Found**: HTTP 404 when updating/deleting non-existent policies
4. **Database Connection**: Automatic retry with exponential backoff

## Testing

### Comprehensive Test Coverage
- **Policy CRUD Operations**: Create, read, update, delete policies
- **Cleanup Operations**: Preview and manual cleanup functionality
- **Edge Cases**: Invalid data, duplicates, non-existent resources
- **Integration**: End-to-end workflow testing

### Running Tests
```bash
# Run all retention policy tests
python -m pytest test_main.py -k "retention" -v

# Run all tests
python -m pytest test_main.py -v
```

## Future Enhancements

### Potential Improvements
1. **Database Storage**: Move policies from memory to database persistence
2. **Advanced Scheduling**: Configurable cleanup schedules beyond hourly
3. **Retention Analytics**: Historical cleanup statistics and trends
4. **Policy Templates**: Pre-defined policy sets for common use cases
5. **Compliance Integration**: Built-in compliance period templates
6. **Archive Support**: Move old logs to archive storage instead of deletion

## Conclusion

The Log Retention Policy feature provides enterprise-grade log lifecycle management with:

- **Flexibility**: Configurable policies for different services and log levels
- **Automation**: Background cleanup with minimal operational overhead
- **Safety**: Preview capabilities and comprehensive error handling
- **Performance**: Efficient cleanup operations with detailed reporting
- **Production Ready**: Robust implementation with comprehensive testing

This feature ensures efficient storage utilization while maintaining compliance with data retention requirements, making it suitable for production environments with varying log management needs.