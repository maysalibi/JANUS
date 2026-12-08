# JANUS — Normalized Relational Database Schema

All timestamps are stored in UTC. Primary keys use UUIDv4 strings or auto-incrementing integers where sequential ordering is required.

## Core Identity & Security
- `roles` (`id`, `name` [ADMIN, EXPERT], `description`, `created_at`)
- `permissions` (`id`, `code`, `description`)
- `role_permissions` (`role_id`, `permission_id`)
- `users` (`id`, `username`, `email`, `full_name`, `password_hash` [Argon2id], `role_id`, `is_active`, `failed_login_attempts`, `locked_until`, `last_login_at`, `created_at`, `updated_at`)
- `user_permissions` (`user_id`, `permission_id`, `granted` [override])
- `user_sessions` (`id`, `user_id`, `token_jti`, `expires_at`, `revoked_at`, `ip_address`, `user_agent`, `created_at`)

## Registered-Person Database & Biometric Index
- `registered_persons` (`id`, `internal_ref` [unique], `national_id_encrypted`, `national_id_hash` [HMAC/SHA-256 for exact lookup], `national_id_masked`, `first_name`, `family_name`, `father_name_encrypted`, `mother_name_encrypted`, `address_encrypted`, `date_of_birth`, `status` [ACTIVE, INACTIVE, DELETED], `biometric_status` [PENDING, PROCESSING, INDEXED, FAILED, REQUIRES_REVIEW], `created_by`, `updated_by`, `created_at`, `updated_at`)
- `person_images` (`id`, `person_id`, `file_path`, `sha256_hash`, `is_primary`, `is_encrypted`, `width`, `height`, `quality_score`, `imported_at`, `created_by`)
- `biometric_embeddings_metadata` (`id`, `person_id`, `person_image_id`, `model_name`, `model_version`, `embedding_dim`, `vector_index_id`, `embedding_path_or_blob`, `status`, `error_message`, `created_at`)
- `biometric_index_versions` (`id`, `version_tag`, `model_name`, `model_version`, `index_type`, `total_vectors`, `index_file_path`, `mapping_file_path`, `is_active`, `created_at`)

## Large-Scale Import Pipeline
- `import_jobs` (`id`, `job_type` [CSV, EXCEL, DIRECTORY], `source_path`, `mapping_config_json`, `status` [PENDING, RUNNING, PAUSED, COMPLETED, FAILED, CANCELLED], `total_records`, `processed_records`, `success_count`, `failed_count`, `skipped_count`, `batch_size`, `checkpoint_offset`, `started_at`, `completed_at`, `error_summary`, `created_by`, `created_at`)
- `import_job_records` (`id`, `import_job_id`, `row_index`, `external_ref`, `person_id`, `status` [SUCCESS, FAILED, SKIPPED], `error_message`, `created_at`)

## Investigation Cases & Work Sessions
- `case_sequences` (`year` [PK], `last_number`)
- `investigation_cases` (`id`, `case_number` [YYYY-NNN unique], `title`, `description`, `category`, `incident_date`, `incident_location`, `status` [OPEN, IN_PROGRESS, CLOSED], `search_outcome_summary`, `opened_at`, `closed_at`, `created_by`, `updated_by`, `created_at`, `updated_at`)
- `case_assignments` (`id`, `case_id`, `user_id`, `assigned_by`, `assigned_at`, `is_active`)
- `case_work_sessions` (`id`, `case_id`, `user_id`, `expert_name_snapshot`, `started_at`, `ended_at`, `last_heartbeat_at`, `duration_seconds`, `status` [ACTIVE, CLOSED, RECOVERED, INTERRUPTED])
- `case_activity_events` (`id`, `case_id`, `user_id`, `user_name_snapshot`, `event_type`, `summary`, `metadata_json`, `created_at`)

## Evidence Vault & Derivatives
- `evidence_files` (`id`, `evidence_ref` [unique], `case_id`, `original_filename`, `stored_filename`, `storage_path`, `media_type` [VIDEO, IMAGE], `mime_type`, `file_size`, `sha256_hash`, `width`, `height`, `duration_seconds`, `fps`, `codec`, `source_description`, `camera_identifier`, `recording_start`, `recording_end`, `acquisition_info`, `status` [VALIDATED, PROCESSING, READY, ARCHIVED, CORRUPTED], `uploaded_by`, `uploaded_at`)
- `evidence_derivatives` (`id`, `parent_evidence_id`, `parent_derivative_id`, `case_id`, `derivative_type` [FRAME, FACE_CROP, ENHANCED], `storage_path`, `sha256_hash`, `operation_name`, `parameters_json`, `software_version`, `created_by`, `created_at`)

## Video Analysis, Frame Extraction & Image Enhancement
- `video_processing_jobs` (`id`, `evidence_id`, `case_id`, `mode` [INTERVAL, RANGE, SCENE, MANUAL], `config_json`, `status`, `progress_percent`, `frames_extracted`, `faces_detected`, `error_message`, `started_at`, `completed_at`, `created_by`, `created_at`)
- `extracted_frames` (`id`, `evidence_id`, `video_job_id`, `case_id`, `derivative_id`, `frame_number`, `timestamp_ms`, `extraction_method`, `storage_path`, `sha256_hash`, `created_at`)
- `face_tracks` (`id`, `evidence_id`, `case_id`, `track_label`, `first_timestamp_ms`, `last_timestamp_ms`, `observation_count`, `created_at`)
- `face_detections` (`id`, `frame_id`, `evidence_id`, `bbox_x`, `bbox_y`, `bbox_w`, `bbox_h`, `confidence`, `landmarks_json`, `quality_metrics_json`, `created_at`)
- `facial_observations` (`id`, `case_id`, `evidence_id`, `frame_id`, `detection_id`, `track_id`, `derivative_id`, `crop_path`, `sha256_hash`, `quality_score`, `quality_metrics_json`, `review_status` [UNREVIEWED, SELECTED, REJECTED, NEEDS_REVIEW], `reviewed_by`, `created_at`)
- `image_enhancement_jobs` (`id`, `case_id`, `source_observation_id`, `source_derivative_id`, `output_derivative_id`, `operations_json`, `quality_before_json`, `quality_after_json`, `status`, `created_by`, `created_at`)

## Facial Recognition & Expert Review
- `recognition_searches` (`id`, `search_ref` [unique], `case_id`, `source_type` [OBSERVATION, DERIVATIVE, EVIDENCE], `source_id`, `source_image_path`, `source_sha256`, `used_enhanced_derivative`, `model_name`, `model_version`, `preprocessing_version`, `similarity_metric`, `threshold_used`, `top_k`, `index_version`, `outcome` [PENDING, CANDIDATES_FOUND, EXPERT_CONFIRMED_ASSOCIATION, NO_SUPPORTED_MATCH, INCONCLUSIVE, FAILED, CANCELLED], `quality_warning`, `error_message`, `initiated_by`, `created_at`, `completed_at`)
- `recognition_candidates` (`id`, `search_id`, `person_id`, `person_image_id`, `rank`, `similarity_score`, `quality_warnings_json`, `person_status_snapshot`, `created_at`)
- `expert_reviews` (`id`, `search_id`, `case_id`, `selected_candidate_id`, `decision` [RETAINED, EXPERT_CONFIRMED_ASSOCIATION, NO_SUPPORTED_MATCH, INCONCLUSIVE, ADDITIONAL_EVIDENCE_REQUIRED], `observations`, `image_quality_limitations`, `technical_limitations`, `supporting_evidence_refs_json`, `reviewed_by`, `expert_name_snapshot`, `created_at`)
- `expert_observations` (`id`, `case_id`, `author_id`, `author_name_snapshot`, `title`, `content`, `created_at`)

## Audit, Reporting & Configuration
- `audit_logs` (`id`, `user_id`, `user_name_snapshot`, `role_snapshot`, `action`, `target_entity_type`, `target_entity_id`, `outcome` [SUCCESS, DENIED, FAILURE], `metadata_json`, `created_at`)
- `generated_reports` (`id`, `report_ref` [unique], `report_type`, `case_id`, `file_path`, `sha256_hash`, `generated_by`, `generated_at`, `metadata_json`)
- `application_settings` (`key` [PK], `value_json`, `description`, `updated_by`, `updated_at`)
