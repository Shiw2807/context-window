# Source Type Filtering Feature

## Overview

This document describes the implementation of the `source_type` query parameter for the log ingestion endpoint in the Log Ingestion Microservice.

## Feature Description

The `source_type` parameter allows filtering of incoming logs during ingestion. When provided, the service will only normalize and store logs that match the specified source type, while rejecting others with a clear response indicating the filtering action.

## Implementation Details

### Core Functions

#### `extract_source_type(raw_data: Dict[str, Any]) -> Optional[str]`
- Extracts source type from various field names in log data
- Supported fields: `source_type`, `type`, `log_type`, `format`, `source_format`, `kind`
- Returns lowercase string for case-insensitive matching
- Returns `None` if no source type field is found

#### `matches_source_type_filter(raw_data: Dict[str, Any], source_type_filter: Optional[str]) -> bool`
- Determines if log data matches the provided source type filter
- Returns `True` if no filter is provided (allows all logs)
- Returns `False` if log has no source type but filter is specified
- Performs case-insensitive comparison

### API Changes

#### Updated Endpoint: `POST /logs`

**New Query Parameter:**
```python
source_type: Optional[str] = Query(
    None, 
    description="Filter logs by source type. Only logs matching this source type will be processed and stored.",
    examples=["application", "system", "audit"]
)
```

**Response Behavior:**
- **Matching logs**: Normal success response with `status: "success"`
- **Filtered logs**: Returns `status: "filtered"` with details about the filtering action

**Example Filtered Response:**
```json
{
    "status": "filtered",
    "message": "Log filtered out due to source_type mismatch",
    "filter": "application",
    "detected_source_type": "system"
}
```

## Usage Examples

### Filtering Application Logs Only
```bash
curl -X POST "http://localhost:8000/logs?source_type=application" \
  -H "Content-Type: application/json" \
  -d '{
    "data": {
      "timestamp": "2024-01-15T10:30:00Z",
      "service": "web-app",
      "level": "INFO",
      "message": "User logged in",
      "source_type": "application"
    }
  }'
```

### Without Filtering (Accepts All)
```bash
curl -X POST "http://localhost:8000/logs" \
  -H "Content-Type: application/json" \
  -d '{
    "data": {
      "timestamp": "2024-01-15T10:30:00Z",
      "service": "web-app",
      "level": "INFO",
      "message": "User logged in",
      "source_type": "application"
    }
  }'
```

## Supported Source Type Fields

The service recognizes source type information from these fields (in order of precedence):

1. `source_type` - Primary field
2. `type` - Generic type field
3. `log_type` - Specific log type field
4. `format` - Format specification
5. `source_format` - Source format specification
6. `kind` - Kubernetes-style kind field

## Test Coverage

### Comprehensive Test Suite

The implementation includes 8 comprehensive test cases covering:

1. **Matching Type**: Logs with matching source_type are accepted
2. **Non-matching Type**: Logs with different source_type are filtered
3. **No Source Type**: Logs without source_type are filtered when filter is specified
4. **No Filter**: All logs are accepted when no filter is provided
5. **Different Fields**: Source type extraction from various field names
6. **Case Insensitive**: Filtering works regardless of case
7. **Empty String**: Empty source_type values are handled correctly
8. **Multiple Fields**: Precedence handling when multiple source type fields exist

### Running Tests

```bash
# Run all source_type related tests
python -m pytest test_main.py -k "source_type" -v

# Run all tests
python -m pytest test_main.py -v
```

## Integration with Existing Features

### Seamless Integration
- **Normalization Logic**: Filtering occurs before normalization, maintaining existing behavior
- **Error Handling**: Consistent error handling and logging patterns
- **Database**: No database schema changes required
- **API Documentation**: Automatic OpenAPI documentation generation
- **Backward Compatibility**: Existing functionality remains unchanged

### Performance Considerations
- **Minimal Overhead**: Filtering adds minimal processing time
- **Early Exit**: Filtered logs exit early, reducing unnecessary processing
- **Memory Efficient**: No additional memory overhead for storage

## Demo Integration

The feature is demonstrated in the updated `demo.py` script, which includes:
- Examples of different source types
- Filtering behavior demonstration
- Comparison between filtered and unfiltered requests

## Future Enhancements

Potential future improvements could include:
- Multiple source type filtering (OR logic)
- Regular expression support for source types
- Source type statistics in the stats endpoint
- Configuration-based source type mapping

## Conclusion

The `source_type` filtering feature provides a clean, efficient way to filter logs during ingestion while maintaining full backward compatibility and following existing project conventions. The implementation is thoroughly tested and well-documented, making it ready for production use.