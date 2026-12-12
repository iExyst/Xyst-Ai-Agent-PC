export interface paths {
    "/.well-known/agent-card.json": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** A2A Agent Card */
        get: operations["a2a_agent_card__well_known_agent_card_json_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/a2a": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** A2A Jsonrpc */
        post: operations["a2a_jsonrpc_a2a_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/delivery-targets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Hermes Job Delivery Targets */
        get: operations["list_hermes_job_delivery_targets_api_cron_delivery_targets_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Hermes Jobs */
        get: operations["list_hermes_jobs_api_cron_jobs_get"];
        put?: never;
        /** Create Pinned Hermes Job */
        post: operations["create_pinned_hermes_job_api_cron_jobs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Job */
        get: operations["get_hermes_job_api_cron_jobs__job_id__get"];
        /** Update Pinned Cron Job */
        put: operations["update_pinned_cron_job_api_cron_jobs__job_id__put"];
        post?: never;
        /** Delete Hermes Job */
        delete: operations["delete_hermes_job_api_cron_jobs__job_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/jobs/{job_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Hermes Job Run */
        post: operations["cancel_hermes_job_run_api_cron_jobs__job_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/jobs/{job_id}/pause": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pause Hermes Job */
        post: operations["pause_hermes_job_api_cron_jobs__job_id__pause_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/jobs/{job_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume Hermes Job */
        post: operations["resume_hermes_job_api_cron_jobs__job_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/jobs/{job_id}/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Hermes Job Runs */
        get: operations["list_hermes_job_runs_api_cron_jobs__job_id__runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cron/jobs/{job_id}/trigger": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Trigger Pinned Hermes Job */
        post: operations["trigger_pinned_hermes_job_api_cron_jobs__job_id__trigger_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Hermes Jobs */
        get: operations["list_hermes_jobs_api_jobs_get"];
        put?: never;
        /** Create Hermes Job */
        post: operations["create_hermes_job_api_jobs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Job */
        get: operations["get_hermes_job_api_jobs__job_id__get"];
        put?: never;
        post?: never;
        /** Delete Hermes Job */
        delete: operations["delete_hermes_job_api_jobs__job_id__delete"];
        options?: never;
        head?: never;
        /** Patch Hermes Job */
        patch: operations["patch_hermes_job_api_jobs__job_id__patch"];
        trace?: never;
    };
    "/api/jobs/{job_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Hermes Job Run */
        post: operations["cancel_hermes_job_run_api_jobs__job_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs/{job_id}/pause": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pause Hermes Job */
        post: operations["pause_hermes_job_api_jobs__job_id__pause_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs/{job_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume Hermes Job */
        post: operations["resume_hermes_job_api_jobs__job_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs/{job_id}/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Run Hermes Job */
        post: operations["run_hermes_job_api_jobs__job_id__run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jobs/{job_id}/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Hermes Job Runs */
        get: operations["list_hermes_job_runs_api_jobs__job_id__runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Hermes Sessions */
        get: operations["list_hermes_sessions_api_sessions_get"];
        put?: never;
        /** Create Hermes Session */
        post: operations["create_hermes_session_api_sessions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/bulk-delete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Bulk Delete Hermes Sessions */
        post: operations["bulk_delete_hermes_sessions_api_sessions_bulk_delete_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/empty": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Empty Hermes Sessions */
        delete: operations["delete_empty_hermes_sessions_api_sessions_empty_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/empty/count": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Count Empty Hermes Sessions */
        get: operations["count_empty_hermes_sessions_api_sessions_empty_count_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Import Hermes Sessions */
        post: operations["import_hermes_sessions_api_sessions_import_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/owner-backfill": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Backfill Hermes Session Owners */
        post: operations["backfill_hermes_session_owners_api_sessions_owner_backfill_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/prune": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Prune Hermes Sessions */
        post: operations["prune_hermes_sessions_api_sessions_prune_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Search Hermes Sessions */
        get: operations["search_hermes_sessions_api_sessions_search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session Stats */
        get: operations["get_hermes_session_stats_api_sessions_stats_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session */
        get: operations["get_hermes_session_api_sessions__session_id__get"];
        put?: never;
        post?: never;
        /** Delete Hermes Session */
        delete: operations["delete_hermes_session_api_sessions__session_id__delete"];
        options?: never;
        head?: never;
        /** Update Hermes Session Metadata */
        patch: operations["update_hermes_session_metadata_api_sessions__session_id__patch"];
        trace?: never;
    };
    "/api/sessions/{session_id}/chat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Complete Hermes Session Chat */
        post: operations["complete_hermes_session_chat_api_sessions__session_id__chat_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/chat/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Stream Hermes Session Chat
         * @description Stream a session turn from durable coordinator events; never run a second agent loop.
         */
        post: operations["stream_hermes_session_chat_api_sessions__session_id__chat_stream_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/chat/submit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Submit Hermes Session Chat */
        post: operations["submit_hermes_session_chat_api_sessions__session_id__chat_submit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Export Hermes Session */
        get: operations["export_hermes_session_api_sessions__session_id__export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/fork": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Fork Hermes Session */
        post: operations["fork_hermes_session_api_sessions__session_id__fork_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/latest-descendant": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session Latest Descendant */
        get: operations["get_hermes_session_latest_descendant_api_sessions__session_id__latest_descendant_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session Messages */
        get: operations["get_hermes_session_messages_api_sessions__session_id__messages_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/messages/around": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session Messages Around */
        get: operations["get_hermes_session_messages_around_api_sessions__session_id__messages_around_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/model": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Lock Hermes Session Model */
        post: operations["lock_hermes_session_model_api_sessions__session_id__model_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/mutation-snapshot": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session Mutation Snapshot */
        get: operations["get_hermes_session_mutation_snapshot_api_sessions__session_id__mutation_snapshot_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/reset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reset Hermes Session */
        post: operations["reset_hermes_session_api_sessions__session_id__reset_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/timeline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session Timeline */
        get: operations["get_hermes_session_timeline_api_sessions__session_id__timeline_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/tool-calls": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Hermes Session Tool Calls */
        get: operations["get_hermes_session_tool_calls_api_sessions__session_id__tool_calls_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/artifacts/{artifact_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Download Artifact */
        get: operations["download_artifact_artifacts__artifact_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/backups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Backup */
        post: operations["create_backup_backups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/backups/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Restore Backup */
        post: operations["restore_backup_backups_restore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** A2A Status */
        get: operations["a2a_status_channels_a2a_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create A2A Credential */
        post: operations["create_a2a_credential_channels_a2a_credential_post"];
        /** Delete A2A Credential */
        delete: operations["delete_a2a_credential_channels_a2a_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/listener": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** A2A Listener Status */
        get: operations["a2a_listener_status_channels_a2a_listener_get"];
        /** Update A2A Listener */
        put: operations["update_a2a_listener_channels_a2a_listener_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/outbound-tasks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List A2A Outbound Tasks */
        get: operations["list_a2a_outbound_tasks_channels_a2a_outbound_tasks_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/outbound-tasks/{task_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get A2A Outbound Task */
        get: operations["get_a2a_outbound_task_channels_a2a_outbound_tasks__task_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/outbound-tasks/{task_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel A2A Outbound Task */
        post: operations["cancel_a2a_outbound_task_channels_a2a_outbound_tasks__task_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/peers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List A2A Outbound Peers */
        get: operations["list_a2a_outbound_peers_channels_a2a_peers_get"];
        put?: never;
        /** Create A2A Outbound Peer */
        post: operations["create_a2a_outbound_peer_channels_a2a_peers_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/peers/{peer_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete A2A Outbound Peer */
        delete: operations["delete_a2a_outbound_peer_channels_a2a_peers__peer_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/peers/{peer_id}/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set A2A Outbound Peer Credential */
        put: operations["set_a2a_outbound_peer_credential_channels_a2a_peers__peer_id__credential_put"];
        post?: never;
        /** Clear A2A Outbound Peer Credential */
        delete: operations["clear_a2a_outbound_peer_credential_channels_a2a_peers__peer_id__credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/a2a/peers/{peer_id}/tasks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Send A2A Outbound Task */
        post: operations["send_a2a_outbound_task_channels_a2a_peers__peer_id__tasks_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/email": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Email Status */
        get: operations["email_status_channels_email_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/email/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Email Credential */
        put: operations["set_email_credential_channels_email_credential_put"];
        post?: never;
        /** Clear Email Credential */
        delete: operations["clear_email_credential_channels_email_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/email/deliveries/{uid_validity}/{uid}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Email Delivery */
        post: operations["reconcile_email_delivery_channels_email_deliveries__uid_validity___uid__reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/identity-bindings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Channel Identity Bindings */
        get: operations["list_channel_identity_bindings_channels_identity_bindings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/identity-links": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Channel Identity Link */
        post: operations["create_channel_identity_link_channels_identity_links_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/identity-links/{link_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Revoke Channel Identity Link */
        delete: operations["revoke_channel_identity_link_channels_identity_links__link_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/identity-links/{link_id}/members": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Add Channel Identity Link Member */
        post: operations["add_channel_identity_link_member_channels_identity_links__link_id__members_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/identity-links/{link_id}/merge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Merge Channel Identity Links */
        post: operations["merge_channel_identity_links_channels_identity_links__link_id__merge_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/irc": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Irc Status */
        get: operations["irc_status_channels_irc_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/irc/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Irc Credential */
        put: operations["set_irc_credential_channels_irc_credential_put"];
        post?: never;
        /** Clear Irc Credential */
        delete: operations["clear_irc_credential_channels_irc_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/irc/deliveries/{message_id}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Irc Delivery */
        post: operations["reconcile_irc_delivery_channels_irc_deliveries__message_id__reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/line": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Line Channel Status */
        get: operations["line_channel_status_channels_line_get"];
        /** Configure Line Channel */
        put: operations["configure_line_channel_channels_line_put"];
        post?: never;
        /** Clear Line Channel */
        delete: operations["clear_line_channel_channels_line_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/line/replies/{event_key}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Line Reply */
        post: operations["reconcile_line_reply_channels_line_replies__event_key__reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/ntfy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ntfy Status */
        get: operations["ntfy_status_channels_ntfy_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/ntfy/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Ntfy Credential */
        put: operations["set_ntfy_credential_channels_ntfy_credential_put"];
        post?: never;
        /** Clear Ntfy Credential */
        delete: operations["clear_ntfy_credential_channels_ntfy_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/ntfy/deliveries/{message_id}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Ntfy Delivery */
        post: operations["reconcile_ntfy_delivery_channels_ntfy_deliveries__message_id__reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/telegram": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Telegram Status */
        get: operations["telegram_status_channels_telegram_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/telegram/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Telegram Credential */
        put: operations["set_telegram_credential_channels_telegram_credential_put"];
        post?: never;
        /** Clear Telegram Credential */
        delete: operations["clear_telegram_credential_channels_telegram_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/telegram/deliveries/{update_id}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Telegram Delivery */
        post: operations["reconcile_telegram_delivery_channels_telegram_deliveries__update_id__reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/telegram/groups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Telegram Allowed Groups */
        put: operations["set_telegram_allowed_groups_channels_telegram_groups_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/telegram/linked-users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Telegram Linked Users */
        get: operations["list_telegram_linked_users_channels_telegram_linked_users_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/telegram/links": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Revoke Telegram Links */
        delete: operations["revoke_telegram_links_channels_telegram_links_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/telegram/pairing": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Telegram Pairing */
        post: operations["create_telegram_pairing_channels_telegram_pairing_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/webhook": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Webhook Status */
        get: operations["webhook_status_channels_webhook_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/webhook/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Webhook Credential */
        post: operations["create_webhook_credential_channels_webhook_credential_post"];
        /** Delete Webhook Credential */
        delete: operations["delete_webhook_credential_channels_webhook_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/webhook/routes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Webhook Routes */
        get: operations["list_webhook_routes_channels_webhook_routes_get"];
        put?: never;
        /** Create Webhook Route */
        post: operations["create_webhook_route_channels_webhook_routes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/webhook/routes/{route_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Webhook Route */
        delete: operations["delete_webhook_route_channels_webhook_routes__route_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/channels/webhook/routes/{route_id}/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Rotate Webhook Route Credential */
        post: operations["rotate_webhook_route_credential_channels_webhook_routes__route_id__credential_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/acp-sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Acp Chat Sessions */
        get: operations["list_acp_chat_sessions_chat_acp_sessions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/acp-sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Acp Chat Session */
        delete: operations["delete_acp_chat_session_chat_acp_sessions__session_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/acp-sessions/{session_id}/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Acp Chat Session Config */
        put: operations["set_acp_chat_session_config_chat_acp_sessions__session_id__config_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/acp-sessions/{session_id}/fork": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Fork Acp Chat Session */
        post: operations["fork_acp_chat_session_chat_acp_sessions__session_id__fork_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Cli Chat Sessions */
        get: operations["list_cli_chat_sessions_chat_sessions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Cli Chat Session */
        get: operations["get_cli_chat_session_chat_sessions__session_id__get"];
        put?: never;
        /** Ensure Cli Chat Session */
        post: operations["ensure_cli_chat_session_chat_sessions__session_id__post"];
        /** Delete Cli Chat Session */
        delete: operations["delete_cli_chat_session_chat_sessions__session_id__delete"];
        options?: never;
        head?: never;
        /** Rename Cli Chat Session */
        patch: operations["rename_cli_chat_session_chat_sessions__session_id__patch"];
        trace?: never;
    };
    "/chat/sessions/{session_id}/turn": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Append Cli Chat Turn */
        post: operations["append_cli_chat_turn_chat_sessions__session_id__turn_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/emergency-stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Emergency Stop */
        post: operations["emergency_stop_emergency_stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/execution/distributions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Execution Distributions */
        get: operations["execution_distributions_execution_distributions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/execution/readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Check Execution Readiness */
        post: operations["check_execution_readiness_execution_readiness_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/data": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Extension Package Data */
        get: operations["list_extension_package_data_extensions_packages_data_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/data/remove": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Remove Extension Package Data */
        post: operations["remove_extension_package_data_extensions_packages_data_remove_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/discover": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Discover Extension Packages */
        post: operations["discover_extension_packages_extensions_packages_discover_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/import-mcp-server": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Import Extension Mcp Server */
        post: operations["import_extension_mcp_server_extensions_packages_import_mcp_server_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/import-skill": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Import Extension Skill */
        post: operations["import_extension_skill_extensions_packages_import_skill_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/install": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Install Extension Package */
        post: operations["install_extension_package_extensions_packages_install_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/installed": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Discover Installed Extension Packages */
        get: operations["discover_installed_extension_packages_extensions_packages_installed_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/packages/remove": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Remove Extension Package */
        post: operations["remove_extension_package_extensions_packages_remove_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/skill-create-directory": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Skill Create Directory */
        get: operations["get_skill_create_directory_extensions_skill_create_directory_get"];
        /** Set Skill Create Directory */
        put: operations["set_skill_create_directory_extensions_skill_create_directory_put"];
        post?: never;
        /** Remove Skill Create Directory */
        delete: operations["remove_skill_create_directory_extensions_skill_create_directory_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/skill-roots": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List External Skill Roots */
        get: operations["list_external_skill_roots_extensions_skill_roots_get"];
        put?: never;
        /** Add External Skill Root */
        post: operations["add_external_skill_root_extensions_skill_roots_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/skill-roots/{root_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove External Skill Root */
        delete: operations["remove_external_skill_root_extensions_skill_roots__root_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/skill-roots/{root_id}/scan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Scan External Skill Root */
        post: operations["scan_external_skill_root_extensions_skill_roots__root_id__scan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/trusted-project-skill-roots": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Trusted Project Skill Roots */
        get: operations["list_trusted_project_skill_roots_extensions_trusted_project_skill_roots_get"];
        put?: never;
        /** Trust Project Skill Root */
        post: operations["trust_project_skill_root_extensions_trusted_project_skill_roots_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/trusted-project-skill-roots/{root_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove Trusted Project Skill Root */
        delete: operations["remove_trusted_project_skill_root_extensions_trusted_project_skill_roots__root_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/extensions/trusted-project-skill-roots/{root_id}/scan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Scan Trusted Project Skill Root */
        post: operations["scan_trusted_project_skill_root_extensions_trusted_project_skill_roots__root_id__scan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Mcp Servers */
        get: operations["list_mcp_servers_mcp_servers_get"];
        put?: never;
        /** Create Mcp Server */
        post: operations["create_mcp_server_mcp_servers_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Mcp Server */
        delete: operations["delete_mcp_server_mcp_servers__server_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/completions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Complete Mcp Argument */
        post: operations["complete_mcp_argument_mcp_servers__server_id__completions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/connect": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Connect Mcp Server */
        post: operations["connect_mcp_server_mcp_servers__server_id__connect_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/disconnect": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Disconnect Mcp Server */
        post: operations["disconnect_mcp_server_mcp_servers__server_id__disconnect_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/oauth": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Mcp Oauth */
        delete: operations["delete_mcp_oauth_mcp_servers__server_id__oauth_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/prompts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** List Mcp Prompts */
        post: operations["list_mcp_prompts_mcp_servers__server_id__prompts_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/prompts/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview Mcp Prompt */
        post: operations["preview_mcp_prompt_mcp_servers__server_id__prompts_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/resource-limits": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Mcp Server Resource Limits */
        put: operations["set_mcp_server_resource_limits_mcp_servers__server_id__resource_limits_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/resource-templates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** List Mcp Resource Templates */
        post: operations["list_mcp_resource_templates_mcp_servers__server_id__resource_templates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/resource-templates/read": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Read Mcp Resource Template */
        post: operations["read_mcp_resource_template_mcp_servers__server_id__resource_templates_read_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/resources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** List Mcp Resources */
        post: operations["list_mcp_resources_mcp_servers__server_id__resources_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/resources/notifications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Drain Mcp Resource Notifications */
        post: operations["drain_mcp_resource_notifications_mcp_servers__server_id__resources_notifications_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/resources/read": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Read Mcp Resource */
        post: operations["read_mcp_resource_mcp_servers__server_id__resources_read_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/resources/subscription": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Set Mcp Resource Subscription */
        post: operations["set_mcp_resource_subscription_mcp_servers__server_id__resources_subscription_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/secrets/{env_name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Mcp Secret */
        put: operations["set_mcp_secret_mcp_servers__server_id__secrets__env_name__put"];
        post?: never;
        /** Delete Mcp Secret */
        delete: operations["delete_mcp_secret_mcp_servers__server_id__secrets__env_name__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/mcp/servers/{server_id}/tools/{tool_name}/permission": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Mcp Tool Permission */
        put: operations["set_mcp_tool_permission_mcp_servers__server_id__tools__tool_name__permission_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/memory": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Search Memory */
        get: operations["search_memory_memory_get"];
        put?: never;
        /** Create Memory */
        post: operations["create_memory_memory_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/memory/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Export Memory */
        get: operations["export_memory_memory_export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/memory/knowledge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Sourced Knowledge */
        post: operations["create_sourced_knowledge_memory_knowledge_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/memory/knowledge/{memory_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Edit Sourced Knowledge */
        put: operations["edit_sourced_knowledge_memory_knowledge__memory_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/memory/{memory_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Edit Memory */
        post: operations["edit_memory_memory__memory_id__post"];
        /** Delete Memory */
        delete: operations["delete_memory_memory__memory_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Models */
        get: operations["models_models_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models/load": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Load Model */
        post: operations["load_model_models_load_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models/unload": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Unload Model */
        post: operations["unload_model_models_unload_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/permissions/grants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Permission Grants */
        get: operations["list_permission_grants_permissions_grants_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/permissions/grants/{scope}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Revoke Permission Grant */
        delete: operations["revoke_permission_grant_permissions_grants__scope__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/permissions/grants/{scope}/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Revoke Session Permission Grant */
        delete: operations["revoke_session_permission_grant_permissions_grants__scope__sessions__session_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Providers */
        get: operations["providers_providers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/brave-search/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Brave Search Credential Status */
        get: operations["brave_search_credential_status_providers_brave_search_credential_get"];
        /** Set Brave Search Credential */
        put: operations["set_brave_search_credential_providers_brave_search_credential_put"];
        post?: never;
        /** Delete Brave Search Credential */
        delete: operations["delete_brave_search_credential_providers_brave_search_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/brave-search/diagnostics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Diagnose Brave Search */
        post: operations["diagnose_brave_search_providers_brave_search_diagnostics_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/diagnostics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Diagnose Model */
        post: operations["diagnose_model_providers_diagnostics_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/lm-studio/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lm Studio Config */
        get: operations["lm_studio_config_providers_lm_studio_config_get"];
        /** Set Lm Studio Endpoint */
        put: operations["set_lm_studio_endpoint_providers_lm_studio_config_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/lm-studio/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lm Studio Credential Status */
        get: operations["lm_studio_credential_status_providers_lm_studio_credential_get"];
        /** Set Lm Studio Credential */
        put: operations["set_lm_studio_credential_providers_lm_studio_credential_put"];
        post?: never;
        /** Delete Lm Studio Credential */
        delete: operations["delete_lm_studio_credential_providers_lm_studio_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/lm-studio/model-estimate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Estimate Lm Studio Model Load */
        post: operations["estimate_lm_studio_model_load_providers_lm_studio_model_estimate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/lm-studio/selection": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Lm Studio Model */
        put: operations["set_lm_studio_model_providers_lm_studio_selection_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Compatible Provider Config */
        get: operations["compatible_provider_config_providers_openai_compatible_config_get"];
        /** Set Compatible Provider Config */
        put: operations["set_compatible_provider_config_providers_openai_compatible_config_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Compatible Provider Credential Status */
        get: operations["compatible_provider_credential_status_providers_openai_compatible_credential_get"];
        /** Set Compatible Provider Credential */
        put: operations["set_compatible_provider_credential_providers_openai_compatible_credential_put"];
        post?: never;
        /** Delete Compatible Provider Credential */
        delete: operations["delete_compatible_provider_credential_providers_openai_compatible_credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/credential/diagnostics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Diagnose Compatible Provider Credential */
        post: operations["diagnose_compatible_provider_credential_providers_openai_compatible_credential_diagnostics_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/profiles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Compatible Provider Profiles */
        get: operations["list_compatible_provider_profiles_providers_openai_compatible_profiles_get"];
        put?: never;
        /** Create Compatible Provider Profile */
        post: operations["create_compatible_provider_profile_providers_openai_compatible_profiles_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/profiles/{profile_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Compatible Provider Profile */
        delete: operations["delete_compatible_provider_profile_providers_openai_compatible_profiles__profile_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/profiles/{profile_id}/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Update Compatible Provider Profile */
        put: operations["update_compatible_provider_profile_providers_openai_compatible_profiles__profile_id__config_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/profiles/{profile_id}/credential": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Compatible Profile Credential */
        put: operations["set_compatible_profile_credential_providers_openai_compatible_profiles__profile_id__credential_put"];
        post?: never;
        /** Clear Compatible Profile Credential */
        delete: operations["clear_compatible_profile_credential_providers_openai_compatible_profiles__profile_id__credential_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/profiles/{profile_id}/credential/diagnostics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Diagnose Compatible Profile Credential */
        post: operations["diagnose_compatible_profile_credential_providers_openai_compatible_profiles__profile_id__credential_diagnostics_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/profiles/{profile_id}/selection": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Select Compatible Profile Model */
        put: operations["select_compatible_profile_model_providers_openai_compatible_profiles__profile_id__selection_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/openai-compatible/selection": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Compatible Provider Model */
        put: operations["set_compatible_provider_model_providers_openai_compatible_selection_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/providers/token-count": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Token Count */
        post: operations["token_count_providers_token_count_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Run History */
        get: operations["run_history_runs_get"];
        put?: never;
        /** Create Run */
        post: operations["create_run_runs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/latest-unfinished": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Latest Unfinished Run */
        get: operations["get_latest_unfinished_run_runs_latest_unfinished_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run */
        get: operations["get_run_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/artifacts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Artifacts */
        get: operations["artifacts_runs__run_id__artifacts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Run */
        post: operations["cancel_run_runs__run_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run Events */
        get: operations["get_run_events_runs__run_id__events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/events/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Stream Run Events */
        get: operations["stream_run_events_runs__run_id__events_stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Export Run Trajectory */
        get: operations["export_run_trajectory_runs__run_id__export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/mcp-reconciliations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Mcp Reconciliations */
        get: operations["get_mcp_reconciliations_runs__run_id__mcp_reconciliations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/pause": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pause Run */
        post: operations["pause_run_runs__run_id__pause_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Plan */
        get: operations["get_plan_runs__run_id__plan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/plan/dispatch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Dispatch Plan */
        post: operations["dispatch_plan_runs__run_id__plan_dispatch_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume Run */
        post: operations["resume_run_runs__run_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decide Run */
        post: operations["decide_run_runs__run_id__review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tasks/{task_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Task */
        post: operations["cancel_task_runs__run_id__tasks__task_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tasks/{task_id}/candidate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Candidate */
        get: operations["get_candidate_runs__run_id__tasks__task_id__candidate_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tasks/{task_id}/integration-preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview Task Integration */
        post: operations["preview_task_integration_runs__run_id__tasks__task_id__integration_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tasks/{task_id}/recovery": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Task Recovery */
        get: operations["get_task_recovery_runs__run_id__tasks__task_id__recovery_get"];
        put?: never;
        /** Decide Task Recovery */
        post: operations["decide_task_recovery_runs__run_id__tasks__task_id__recovery_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tasks/{task_id}/recovery/actions/{model_call_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Attach Saved Task Action */
        post: operations["attach_saved_task_action_runs__run_id__tasks__task_id__recovery_actions__model_call_id__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tasks/{task_id}/recovery/commands/{model_call_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Task Command */
        post: operations["reconcile_task_command_runs__run_id__tasks__task_id__recovery_commands__model_call_id__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tasks/{task_id}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decide Candidate */
        post: operations["decide_candidate_runs__run_id__tasks__task_id__review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tools/{call_id}/mcp-reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Mcp Effect */
        post: operations["reconcile_mcp_effect_runs__run_id__tools__call_id__mcp_reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tools/{call_id}/result": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Public Tool Result */
        get: operations["get_public_tool_result_runs__run_id__tools__call_id__result_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/tools/{call_id}/workspace-write-reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Workspace Write Not Applied */
        post: operations["reconcile_workspace_write_not_applied_runs__run_id__tools__call_id__workspace_write_reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/usage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run Usage */
        get: operations["get_run_usage_runs__run_id__usage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/validation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Project Validation */
        get: operations["get_project_validation_runs__run_id__validation_get"];
        put?: never;
        /** Run Project Validation */
        post: operations["run_project_validation_runs__run_id__validation_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/validation/{call_id}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Project Validation */
        post: operations["reconcile_project_validation_runs__run_id__validation__call_id__reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/webhook-delivery": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Webhook Delivery */
        get: operations["get_webhook_delivery_runs__run_id__webhook_delivery_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/webhook-delivery/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Webhook Delivery */
        post: operations["reconcile_webhook_delivery_runs__run_id__webhook_delivery_reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/workspace-changes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run Workspace Changes */
        get: operations["get_run_workspace_changes_runs__run_id__workspace_changes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/runs/{run_id}/workspace-write-reconciliations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Workspace Write Reconciliations */
        get: operations["get_workspace_write_reconciliations_runs__run_id__workspace_write_reconciliations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/schedules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Schedules */
        get: operations["schedules_schedules_get"];
        put?: never;
        /** Create Schedule */
        post: operations["create_schedule_schedules_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/schedules/{schedule_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Schedule */
        get: operations["get_schedule_schedules__schedule_id__get"];
        put?: never;
        post?: never;
        /** Delete Schedule */
        delete: operations["delete_schedule_schedules__schedule_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/schedules/{schedule_id}/delivery": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Schedule Delivery Destinations */
        put: operations["set_schedule_delivery_destinations_schedules__schedule_id__delivery_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/schedules/{schedule_id}/enabled": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Schedule Enabled */
        put: operations["set_schedule_enabled_schedules__schedule_id__enabled_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/schedules/{schedule_id}/executions/{execution_id}/delivery/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile Schedule Delivery */
        post: operations["reconcile_schedule_delivery_schedules__schedule_id__executions__execution_id__delivery_reconcile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/schedules/{schedule_id}/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Trigger Schedule Now */
        post: operations["trigger_schedule_now_schedules__schedule_id__run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/shutdown": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Shutdown */
        post: operations["shutdown_shutdown_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Skills */
        get: operations["skills_skills_get"];
        put?: never;
        /** Create Skill */
        post: operations["create_skill_skills_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Skill */
        get: operations["get_skill_skills__skill_id__get"];
        put?: never;
        post?: never;
        /** Delete Skill */
        delete: operations["delete_skill_skills__skill_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/disabled": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Skill Disabled */
        put: operations["set_skill_disabled_skills__skill_id__disabled_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/lifecycle": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Skill Lifecycle */
        get: operations["skill_lifecycle_skills__skill_id__lifecycle_get"];
        put?: never;
        /** Decide Skill Lifecycle */
        post: operations["decide_skill_lifecycle_skills__skill_id__lifecycle_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/pin": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Skill Pin */
        put: operations["set_skill_pin_skills__skill_id__pin_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Revise Skill */
        post: operations["revise_skill_skills__skill_id__versions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Skill Version */
        get: operations["skill_version_skills__skill_id__versions__version__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/credentials": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Skill Credential Status */
        get: operations["skill_credential_status_skills__skill_id__versions__version__credentials_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/credentials/{env_name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Skill Credential */
        put: operations["set_skill_credential_skills__skill_id__versions__version__credentials__env_name__put"];
        post?: never;
        /** Delete Skill Credential */
        delete: operations["delete_skill_credential_skills__skill_id__versions__version__credentials__env_name__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/evaluations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Evaluate Skill */
        post: operations["evaluate_skill_skills__skill_id__versions__version__evaluations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Export Skill Package */
        get: operations["export_skill_package_skills__skill_id__versions__version__export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/node-readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Check Skill Node Runtime */
        post: operations["check_skill_node_runtime_skills__skill_id__versions__version__node_readiness_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/npm-dependency-locks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Skill Npm Dependency Locks */
        get: operations["list_skill_npm_dependency_locks_skills__skill_id__versions__version__npm_dependency_locks_get"];
        /** Save Skill Npm Dependency Lock */
        put: operations["save_skill_npm_dependency_lock_skills__skill_id__versions__version__npm_dependency_locks_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/npm-dependency-locks/inspect": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Inspect Skill Npm Dependency Lock */
        post: operations["inspect_skill_npm_dependency_lock_skills__skill_id__versions__version__npm_dependency_locks_inspect_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/npm-dependency-locks/{environment_digest}/acquire": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Acquire Skill Npm Dependency Tarballs */
        post: operations["acquire_skill_npm_dependency_tarballs_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__acquire_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/npm-dependency-locks/{environment_digest}/install": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Install Skill Npm Dependency Environment */
        post: operations["install_skill_npm_dependency_environment_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__install_post"];
        /** Remove Skill Npm Dependency Environment */
        delete: operations["remove_skill_npm_dependency_environment_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__install_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/npm-dependency-locks/{environment_digest}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Review Skill Npm Dependency Lock */
        post: operations["review_skill_npm_dependency_lock_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/python-dependency-locks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Skill Python Dependency Locks */
        get: operations["list_skill_python_dependency_locks_skills__skill_id__versions__version__python_dependency_locks_get"];
        /** Save Skill Python Dependency Lock */
        put: operations["save_skill_python_dependency_lock_skills__skill_id__versions__version__python_dependency_locks_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/python-dependency-locks/resolve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resolve Skill Python Dependencies */
        post: operations["resolve_skill_python_dependencies_skills__skill_id__versions__version__python_dependency_locks_resolve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/python-dependency-locks/{environment_digest}/acquire": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Acquire Skill Python Dependency Wheelhouse */
        post: operations["acquire_skill_python_dependency_wheelhouse_skills__skill_id__versions__version__python_dependency_locks__environment_digest__acquire_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/python-dependency-locks/{environment_digest}/install": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Install Skill Python Dependency Environment */
        post: operations["install_skill_python_dependency_environment_skills__skill_id__versions__version__python_dependency_locks__environment_digest__install_post"];
        /** Remove Skill Python Dependency Environment */
        delete: operations["remove_skill_python_dependency_environment_skills__skill_id__versions__version__python_dependency_locks__environment_digest__install_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/python-dependency-locks/{environment_digest}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Review Skill Python Dependency Lock */
        post: operations["review_skill_python_dependency_lock_skills__skill_id__versions__version__python_dependency_locks__environment_digest__review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/python-readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Check Skill Python Dependencies */
        post: operations["check_skill_python_dependencies_skills__skill_id__versions__version__python_readiness_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/skills/{skill_id}/versions/{version}/trials": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Eligible Skill Trials */
        get: operations["eligible_skill_trials_skills__skill_id__versions__version__trials_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/procedures": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Specialist Procedures */
        get: operations["list_specialist_procedures_specialists_procedures_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/profiles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Specialist Profiles */
        get: operations["list_specialist_profiles_specialists_profiles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/profiles/{role}/identity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Specialist Identity */
        put: operations["set_specialist_identity_specialists_profiles__role__identity_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/profiles/{role}/instructions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Specialist Instructions */
        put: operations["set_specialist_instructions_specialists_profiles__role__instructions_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/profiles/{role}/memory": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Specialist Memory */
        get: operations["list_specialist_memory_specialists_profiles__role__memory_get"];
        put?: never;
        /** Save Specialist Memory */
        post: operations["save_specialist_memory_specialists_profiles__role__memory_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/profiles/{role}/memory/{memory_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Specialist Memory */
        delete: operations["delete_specialist_memory_specialists_profiles__role__memory__memory_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/profiles/{role}/procedure": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Specialist Procedure */
        put: operations["set_specialist_procedure_specialists_profiles__role__procedure_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/specialists/profiles/{role}/route": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Specialist Route */
        put: operations["set_specialist_route_specialists_profiles__role__route_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/system/resources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** System Resources */
        get: operations["system_resources_system_resources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/audio/transcriptions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Openai Compatible Audio Transcription */
        post: operations["openai_compatible_audio_transcription_v1_audio_transcriptions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/capabilities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Api Capabilities */
        get: operations["api_capabilities_v1_capabilities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/chat/completions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Openai Compatible Chat Completion */
        post: operations["openai_compatible_chat_completion_v1_chat_completions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/files": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Openai Files List */
        get: operations["openai_files_list_v1_files_get"];
        put?: never;
        /** Openai Files Create */
        post: operations["openai_files_create_v1_files_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/files/{file_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Openai Files Retrieve */
        get: operations["openai_files_retrieve_v1_files__file_id__get"];
        put?: never;
        post?: never;
        /** Openai Files Delete */
        delete: operations["openai_files_delete_v1_files__file_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/files/{file_id}/content": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Openai Files Content */
        get: operations["openai_files_content_v1_files__file_id__content_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Openai Compatible Models */
        get: operations["openai_compatible_models_v1_models_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/responses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Openai Compatible Responses */
        post: operations["openai_compatible_responses_v1_responses_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/responses/{response_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Compat Response */
        get: operations["get_compat_response_v1_responses__response_id__get"];
        put?: never;
        post?: never;
        /** Delete Compat Response */
        delete: operations["delete_compat_response_v1_responses__response_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Submit Compat Run */
        post: operations["submit_compat_run_v1_runs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Compat Run */
        get: operations["get_compat_run_v1_runs__run_id__get"];
        put?: never;
        post?: never;
        /** Cancel Compat Run */
        delete: operations["cancel_compat_run_v1_runs__run_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/runs/{run_id}/approval": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Approve Compat Run */
        post: operations["approve_compat_run_v1_runs__run_id__approval_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/runs/{run_id}/clarify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Clarify Compat Run */
        post: operations["clarify_compat_run_v1_runs__run_id__clarify_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/runs/{run_id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Stream Run Events */
        get: operations["stream_run_events_v1_runs__run_id__events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/runs/{run_id}/steer": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Steer Compat Run */
        post: operations["steer_compat_run_v1_runs__run_id__steer_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/runs/{run_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop Compat Run */
        post: operations["stop_compat_run_v1_runs__run_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/webhooks/inbound": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Receive Webhook */
        post: operations["receive_webhook_webhooks_inbound_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/webhooks/line": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Receive Line Webhook */
        post: operations["receive_line_webhook_webhooks_line_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/webhooks/routes/{route_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Receive Configured Webhook */
        post: operations["receive_configured_webhook_webhooks_routes__route_id__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** A2ACredentialRecord */
        A2ACredentialRecord: {
            /** Configured */
            configured: boolean;
            /** Secret */
            secret: string;
        };
        /** A2AListenerSettings */
        A2AListenerSettings: {
            /**
             * Allow Network
             * @default false
             */
            allow_network: boolean;
            /**
             * Bind Address
             * @default 127.0.0.1
             * @enum {string}
             */
            bind_address: "127.0.0.1" | "0.0.0.0";
            /** Enabled */
            enabled: boolean;
            /**
             * Port
             * @default 8766
             */
            port: number;
            /** Tls Cert Path */
            tls_cert_path?: string | null;
            /** Tls Key Path */
            tls_key_path?: string | null;
        };
        /** A2AListenerStatus */
        A2AListenerStatus: {
            /** Allow Network */
            allow_network: boolean;
            /**
             * Bind Address
             * @enum {string}
             */
            bind_address: "127.0.0.1" | "0.0.0.0";
            /** Enabled */
            enabled: boolean;
            /** Listening */
            listening: boolean;
            /** Port */
            port: number;
            /** Tls Cert Path */
            tls_cert_path?: string | null;
            /** Tls Key Path */
            tls_key_path?: string | null;
        };
        /** A2AOutboundPeerCreate */
        A2AOutboundPeerCreate: {
            /** Agent Card Url */
            agent_card_url: string;
            /**
             * Bearer Token
             * Format: password
             */
            bearer_token: string;
            /** Name */
            name: string;
        };
        /** A2AOutboundPeerCredential */
        A2AOutboundPeerCredential: {
            /**
             * Bearer Token
             * Format: password
             */
            bearer_token: string;
        };
        /** A2AOutboundPeerRecord */
        A2AOutboundPeerRecord: {
            /** Agent Card Url */
            agent_card_url: string;
            /** Configured */
            configured: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Name */
            name: string;
        };
        /** A2AOutboundTaskCreate */
        A2AOutboundTaskCreate: {
            /** Audio Data Url */
            audio_data_url?: string | null;
            /** Audio Filename */
            audio_filename?: string | null;
            /** Document Data Url */
            document_data_url?: string | null;
            /** Document Filename */
            document_filename?: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Image Data Url */
            image_data_url?: string | null;
            /** Text */
            text: string;
        };
        /** A2AOutboundTaskRecord */
        A2AOutboundTaskRecord: {
            /** Cancel Error */
            cancel_error: string | null;
            /**
             * Cancel State
             * @enum {string}
             */
            cancel_state: "not_requested" | "sending" | "sent" | "unknown";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error */
            error: string | null;
            /** Id */
            id: string;
            /** Idempotency Key */
            idempotency_key: string;
            /** Peer Id */
            peer_id: string;
            /** Remote Context Id */
            remote_context_id: string | null;
            /** Remote Task */
            remote_task: {
                [key: string]: unknown;
            } | null;
            /** Remote Task Id */
            remote_task_id: string | null;
            /**
             * State
             * @enum {string}
             */
            state: "sending" | "sent" | "unknown";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** ApiCapabilities */
        ApiCapabilities: {
            auth: components["schemas"]["ApiCapabilitiesAuth"];
            /** Endpoints */
            endpoints: {
                [key: string]: components["schemas"]["ApiCapabilityEndpoint"];
            };
            /** Features */
            features: {
                [key: string]: boolean;
            };
            /**
             * Object
             * @default xaa.api_server.capabilities
             * @constant
             */
            object: "xaa.api_server.capabilities";
            /**
             * Platform
             * @default xaa
             * @constant
             */
            platform: "xaa";
            runtime: components["schemas"]["ApiCapabilitiesRuntime"];
        };
        /** ApiCapabilitiesAuth */
        ApiCapabilitiesAuth: {
            /**
             * Required
             * @default true
             * @constant
             */
            required: true;
            /**
             * Type
             * @default bearer
             * @constant
             */
            type: "bearer";
        };
        /** ApiCapabilitiesRuntime */
        ApiCapabilitiesRuntime: {
            /**
             * Mode
             * @default local_first
             * @constant
             */
            mode: "local_first";
            /**
             * Split Runtime
             * @default false
             * @constant
             */
            split_runtime: false;
            /**
             * Tool Execution
             * @default coordinator
             * @constant
             */
            tool_execution: "coordinator";
        };
        /** ApiCapabilityEndpoint */
        ApiCapabilityEndpoint: {
            /**
             * Method
             * @enum {string}
             */
            method: "GET" | "POST" | "PATCH" | "DELETE";
            /** Path */
            path: string;
        };
        /** ArtifactRecord */
        ArtifactRecord: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Media Type */
            media_type: string;
            /** Original Filename */
            original_filename?: string | null;
            /** Provenance */
            provenance: string;
            /** Run Id */
            run_id: string;
            /** Sha256 */
            sha256: string;
            /** Size Bytes */
            size_bytes: number;
        };
        /** CLIChatAttachmentRecord */
        CLIChatAttachmentRecord: {
            /** Artifact Id */
            artifact_id: string;
            /** Filename */
            filename: string;
            /**
             * Media Type
             * @enum {string}
             */
            media_type: "image/png" | "image/jpeg" | "image/gif" | "image/webp" | "application/pdf" | "application/vnd.openxmlformats-officedocument.wordprocessingml.document" | "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" | "text/plain" | "text/markdown" | "text/csv" | "audio/wav";
            /** Size Bytes */
            size_bytes: number;
        };
        /** CLIChatMessageRecord */
        CLIChatMessageRecord: {
            /** Attachments */
            attachments: components["schemas"]["CLIChatAttachmentRecord"][];
            /**
             * Compacted
             * @default false
             */
            compacted: boolean;
            /** Content */
            content: string;
            /**
             * Role
             * @enum {string}
             */
            role: "system" | "developer" | "user" | "assistant" | "tool";
            /** Run Id */
            run_id: string | null;
        };
        /** CLIChatSessionRecord */
        CLIChatSessionRecord: {
            /**
             * Has Older Compacted Messages
             * @default false
             */
            has_older_compacted_messages: boolean;
            /** Messages */
            messages: components["schemas"]["CLIChatMessageRecord"][];
            /**
             * Mode
             * @enum {string}
             */
            mode: "observe" | "workspace";
            /** Model */
            model: string;
            /** Session Id */
            session_id: string;
            /** Title */
            title: string;
            /** Workspace */
            workspace: string | null;
        };
        /** CLIChatSessionSettings */
        CLIChatSessionSettings: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "observe" | "workspace";
            /** Model */
            model: string;
            /** Workspace */
            workspace?: string | null;
        };
        /** CLIChatSessionSummary */
        CLIChatSessionSummary: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "observe" | "workspace";
            /** Model */
            model: string;
            /** Session Id */
            session_id: string;
            /** Title */
            title: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Workspace */
            workspace: string | null;
        };
        /** CLIChatSessionTitle */
        CLIChatSessionTitle: {
            /** Title */
            title: string;
        };
        /** CLIChatTurnRequest */
        CLIChatTurnRequest: {
            /** Assistant Message */
            assistant_message: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "observe" | "workspace";
            /** Model */
            model: string;
            /** Run Id */
            run_id: string;
            /** User Message */
            user_message: string;
            /** Workspace */
            workspace?: string | null;
        };
        /** ChannelIdentityBinding */
        ChannelIdentityBinding: {
            /** Account Id */
            account_id: string;
            /** Authorized */
            authorized: boolean;
            /** Channel */
            channel: string;
            /** External Identity */
            external_identity: string;
            /** Id */
            id: string;
            /** Identity Link Id */
            identity_link_id: string | null;
            /** Link Created At */
            link_created_at: string | null;
            /** Session Channel */
            session_channel: string;
            /** Session Id */
            session_id: string;
            /** Title */
            title: string | null;
        };
        /** ChannelIdentityLinkMemberRequest */
        ChannelIdentityLinkMemberRequest: {
            /** Binding Id */
            binding_id: string;
            /**
             * Confirmed
             * @constant
             */
            confirmed: true;
        };
        /** ChannelIdentityLinkMemberResponse */
        ChannelIdentityLinkMemberResponse: {
            /** Binding Id */
            binding_id: string;
            /** Link Id */
            link_id: string;
            /** Shared Session Id */
            shared_session_id: string;
        };
        /** ChannelIdentityLinkRecord */
        ChannelIdentityLinkRecord: {
            /** Id */
            id: string;
            /** Shared History Binding Id */
            shared_history_binding_id: string;
        };
        /** ChannelIdentityLinkRequest */
        ChannelIdentityLinkRequest: {
            /** Binding Ids */
            binding_ids: string[];
            /** Shared History Binding Id */
            shared_history_binding_id: string;
        };
        /** CommandGrant */
        CommandGrant: {
            /**
             * Backend
             * @default wsl-bubblewrap-v1
             * @enum {string}
             */
            backend: "wsl-bubblewrap-v1" | "windows-appcontainer-v1" | "docker-local-v1" | "ssh-wsl-bubblewrap-v1";
            /** Distribution */
            distribution: string;
            /**
             * Docker Network Access
             * @default false
             */
            docker_network_access: boolean;
            /**
             * Docker Session Export
             * @default false
             */
            docker_session_export: boolean;
            /**
             * Docker Session Reuse
             * @default false
             */
            docker_session_reuse: boolean;
            /** Image Reference */
            image_reference?: string | null;
            /**
             * Max Seconds
             * @default 30
             */
            max_seconds: number;
            /** Profile Sha256 */
            profile_sha256: string;
            /** Ssh Identity File */
            ssh_identity_file?: string | null;
        };
        /** CompatibleProviderConfigRecord */
        CompatibleProviderConfigRecord: {
            /** Endpoint */
            endpoint: string | null;
            /** Selected Model */
            selected_model: string | null;
        };
        /** CompatibleProviderConfigRequest */
        CompatibleProviderConfigRequest: {
            /** Endpoint */
            endpoint: string;
        };
        /** CompatibleProviderCredentialDiagnostic */
        CompatibleProviderCredentialDiagnostic: {
            /** Message */
            message: string;
            /** Model Count */
            model_count: number | null;
            /**
             * Status
             * @enum {string}
             */
            status: "reachable" | "rejected" | "unavailable";
        };
        /** CompatibleProviderProfileCreate */
        CompatibleProviderProfileCreate: {
            /** Endpoint */
            endpoint: string;
            /** Id */
            id: string;
        };
        /** CompatibleProviderProfileDeleteRecord */
        CompatibleProviderProfileDeleteRecord: {
            /** Deleted */
            deleted: boolean;
            /** Id */
            id: string;
        };
        /** CompatibleProviderProfileRecord */
        CompatibleProviderProfileRecord: {
            /** Credential Configured */
            credential_configured: boolean;
            /** Endpoint */
            endpoint: string;
            /** Id */
            id: string;
            /** Selected Model */
            selected_model: string | null;
        };
        /** CompatibleProviderSelectionRequest */
        CompatibleProviderSelectionRequest: {
            /** Model */
            model?: string | null;
        };
        /** CreateMCPServerRequest */
        CreateMCPServerRequest: {
            /** Args */
            args?: string[];
            /**
             * Command
             * @default
             */
            command: string;
            /** Cpu Limit Percent */
            cpu_limit_percent?: number | null;
            /** Cwd */
            cwd?: string | null;
            /** Endpoint */
            endpoint?: string | null;
            /** Memory Limit Mb */
            memory_limit_mb?: number | null;
            /** Name */
            name: string;
            /**
             * Network Isolation
             * @description Defaults to network isolation for stdio servers; HTTP transports are unaffected.
             */
            network_isolation?: boolean | null;
            /**
             * Protocol Mode
             * @default auto
             * @enum {string}
             */
            protocol_mode: "auto" | "legacy";
            /** Roots */
            roots?: string[];
            /** Secret Env */
            secret_env?: string[];
            /**
             * Transport
             * @default stdio
             * @enum {string}
             */
            transport: "stdio" | "streamable_http";
            /**
             * Trust Environment
             * @default false
             */
            trust_environment: boolean;
        };
        /** CreateRunRequest */
        CreateRunRequest: {
            /** Acceptance Criteria */
            acceptance_criteria?: string[];
            /**
             * Allow Procedure Drafting
             * @default false
             */
            allow_procedure_drafting: boolean;
            /**
             * Allow Procedure Resource Removal
             * @default false
             */
            allow_procedure_resource_removal: boolean;
            /**
             * Allow Procedure Resource Revision
             * @default false
             */
            allow_procedure_resource_revision: boolean;
            /**
             * Allow Procedure Revision
             * @default false
             */
            allow_procedure_revision: boolean;
            /**
             * Approved Browser
             * @default false
             */
            approved_browser: boolean;
            /**
             * Approved Browser Download
             * @default false
             */
            approved_browser_download: boolean;
            /**
             * Approved Browser Interaction
             * @default false
             */
            approved_browser_interaction: boolean;
            /**
             * Approved Browser Submission
             * @default false
             */
            approved_browser_submission: boolean;
            /** Approved Mcp Sampling Servers */
            approved_mcp_sampling_servers?: string[];
            /** Approved Mcp Tools */
            approved_mcp_tools?: string[];
            /** Approved Web Hosts */
            approved_web_hosts?: string[];
            /**
             * Approved Web Search
             * @default false
             */
            approved_web_search: boolean;
            /** Audio */
            audio?: string | null;
            /** Audio Filename */
            audio_filename?: string | null;
            /** Client Request Id */
            client_request_id?: string | null;
            command_grant?: components["schemas"]["CommandGrant"] | null;
            /** Document */
            document?: string | null;
            /** Document Filename */
            document_filename?: string | null;
            /** File Checks */
            file_checks?: components["schemas"]["FileContentCheck"][];
            /** Frequency Penalty */
            frequency_penalty?: number | null;
            /** Image */
            image?: string | null;
            /** Image Filename */
            image_filename?: string | null;
            /** Logit Bias */
            logit_bias?: {
                [key: string]: number;
            } | null;
            /**
             * Max Iterations
             * @default 8
             */
            max_iterations: number;
            /** Max Output Tokens */
            max_output_tokens?: number | null;
            /**
             * Max Seconds
             * @default 900
             */
            max_seconds: number;
            /** Max Total Tokens */
            max_total_tokens?: number | null;
            /**
             * Mode
             * @default observe
             * @enum {string}
             */
            mode: "observe" | "workspace";
            /** Model */
            model?: string | null;
            /** Objective */
            objective: string;
            /**
             * Owner Interaction Available
             * @default false
             */
            owner_interaction_available: boolean;
            /** Owner Session Id */
            owner_session_id?: string | null;
            /**
             * Pre Inference Token Reservations
             * @description Require exact prompt counting and a durable token hold before each inference.
             * @default false
             */
            pre_inference_token_reservations: boolean;
            /** Presence Penalty */
            presence_penalty?: number | null;
            /** Procedure Npm Environment Digest */
            procedure_npm_environment_digest?: string | null;
            /** Procedure Python Environment Digest */
            procedure_python_environment_digest?: string | null;
            procedure_trial?: components["schemas"]["SkillTrial"] | null;
            /** Seed */
            seed?: number | null;
            /** Specialist Credential Grants */
            specialist_credential_grants?: components["schemas"]["SpecialistCredentialGrant"][];
            /** Stop Sequences */
            stop_sequences?: string[] | null;
            /** Temperature */
            temperature?: number | null;
            /** Top K */
            top_k?: number | null;
            /** Top P */
            top_p?: number | null;
            /** Transcription Model */
            transcription_model?: string | null;
            /**
             * Transcription Provider
             * @default openai_compatible
             * @enum {string}
             */
            transcription_provider: "openai_compatible" | "windows_offline";
            /** Transcription Url */
            transcription_url?: string | null;
            /** Workspace */
            workspace?: string | null;
        };
        /** CreateScheduleRequest */
        CreateScheduleRequest: {
            /** Acceptance Criteria */
            acceptance_criteria?: string[];
            /** Cron Expression */
            cron_expression?: string | null;
            /** Email Failure Address */
            email_failure_address?: string | null;
            /** Email User Address */
            email_user_address?: string | null;
            /**
             * Frequency
             * @enum {string}
             */
            frequency: "once" | "daily" | "weekly" | "cron";
            /**
             * Max Iterations
             * @default 8
             */
            max_iterations: number;
            /**
             * Max Seconds
             * @default 900
             */
            max_seconds: number;
            /**
             * Missed Run Policy
             * @default skip
             * @enum {string}
             */
            missed_run_policy: "skip" | "run_once";
            /**
             * Mode
             * @default observe
             * @enum {string}
             */
            mode: "observe" | "authorized_automation";
            /** Model */
            model: string;
            /** Name */
            name?: string | null;
            /** Objective */
            objective: string;
            /** Quiet Hours */
            quiet_hours?: string | null;
            /** Start At */
            start_at: string;
            /** Telegram Failure User Id */
            telegram_failure_user_id?: string | null;
            /** Telegram User Id */
            telegram_user_id?: string | null;
            /** Timezone */
            timezone: string;
            /** Workspace */
            workspace?: string | null;
        };
        /** DistributionInventory */
        DistributionInventory: {
            /** Distributions */
            distributions: components["schemas"]["InstalledDistribution"][];
            /**
             * State
             * @enum {string}
             */
            state: "available" | "unsupported" | "unavailable";
        };
        /** EmailCredentialRequest */
        EmailCredentialRequest: {
            /** Address */
            address: string;
            /** Allowed Senders */
            allowed_senders: string[];
            /** Authserv Id */
            authserv_id: string;
            /** Imap Host */
            imap_host: string;
            /**
             * Imap Port
             * @default 993
             */
            imap_port: number;
            /**
             * Password
             * Format: password
             */
            password: string;
            /** Smtp Host */
            smtp_host: string;
            /**
             * Smtp Port
             * @default 587
             */
            smtp_port: number;
            /**
             * Smtp Security
             * @default starttls
             * @enum {string}
             */
            smtp_security: "starttls" | "tls";
        };
        /** EmailCredentialStatus */
        EmailCredentialStatus: {
            /** Address */
            address: string | null;
            /** Authorized Senders */
            authorized_senders: string[];
            /** Configured */
            configured: boolean;
            /** Deliveries */
            deliveries: {
                [key: string]: number;
            };
            /** Processed Messages */
            processed_messages: number;
            /** Unknown Deliveries */
            unknown_deliveries: components["schemas"]["EmailUnknownDelivery"][];
        };
        /** EmailDeliveryReconciliation */
        EmailDeliveryReconciliation: {
            /**
             * Confirmed Destination Checked
             * @constant
             */
            confirmed_destination_checked: true;
            /**
             * Resolution
             * @enum {string}
             */
            resolution: "delivered" | "retry";
        };
        /** EmailUnknownDelivery */
        EmailUnknownDelivery: {
            /** Run Id */
            run_id: string | null;
            /** Sender */
            sender: string | null;
            /** Uid */
            uid: string;
            /** Uid Validity */
            uid_validity: string;
            /** Updated At */
            updated_at: string;
        };
        /** EmergencyStopResult */
        EmergencyStopResult: {
            /**
             * Status
             * @constant
             */
            status: "stopping";
        };
        /** EvaluationRecord */
        EvaluationRecord: {
            /**
             * Actor
             * @constant
             */
            actor: "local-user";
            /** Confirmed Criteria */
            confirmed_criteria: number[];
            /** Criteria */
            criteria: string[];
            /**
             * Evaluated At
             * Format: date-time
             */
            evaluated_at: string;
            /** Id */
            id: string;
            /** Rationale */
            rationale: string;
            /** Snapshot Sha256 */
            snapshot_sha256: string;
            /** Trials */
            trials: components["schemas"]["EvaluationTrialRecord"][];
        };
        /** EvaluationTrialRecord */
        EvaluationTrialRecord: {
            /** Case Description */
            case_description: string;
            /** Final Review Sequence */
            final_review_sequence: number;
            /** Objective */
            objective: string;
            /** Run Id */
            run_id: string;
            /** Run Revision */
            run_revision: number;
        };
        /** ExecutionPolicy */
        ExecutionPolicy: {
            /**
             * Cpu Percent
             * @default 50
             * @constant
             */
            cpu_percent: 50;
            /**
             * Max Active Executions Per Distribution
             * @default 2
             * @constant
             */
            max_active_executions_per_distribution: 2;
            /**
             * Max Seconds
             * @default 30
             * @constant
             */
            max_seconds: 30;
            /**
             * Memory Bytes
             * @default 134217728
             * @constant
             */
            memory_bytes: 134217728;
            /**
             * Network
             * @default denied
             * @constant
             */
            network: "denied";
            /**
             * Output Bytes
             * @default 1048576
             * @constant
             */
            output_bytes: 1048576;
            /**
             * Private Workspace Bytes
             * @default 33554432
             * @constant
             */
            private_workspace_bytes: 33554432;
            /**
             * Tasks
             * @default 32
             * @constant
             */
            tasks: 32;
            /**
             * Workspace Changes
             * @default private_copy_only
             * @constant
             */
            workspace_changes: "private_copy_only";
        };
        /** FileContentCheck */
        FileContentCheck: {
            /** Expected Content */
            expected_content: string;
            /** Path */
            path: string;
        };
        /** FunctionCall */
        FunctionCall: {
            /** Arguments */
            arguments: string;
            /** Name */
            name: string;
        };
        /** GPUResourceSnapshot */
        GPUResourceSnapshot: {
            /** Device Id */
            device_id?: string | null;
            /** Memory Free Bytes */
            memory_free_bytes: number | null;
            /** Memory Total Bytes */
            memory_total_bytes: number | null;
            /** Name */
            name: string;
            /** Utilization Percent */
            utilization_percent: number | null;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * HermesBulkDeleteSessionsRequest
         * @description Explicit bounded list of local session IDs to delete.
         */
        HermesBulkDeleteSessionsRequest: {
            /** Ids */
            ids: string[];
        };
        /** HermesCronJobUpdateRequest */
        HermesCronJobUpdateRequest: {
            /** Updates */
            updates: {
                [key: string]: unknown;
            };
        };
        /** HermesJobCreateRequest */
        HermesJobCreateRequest: {
            /** Catch Up */
            catch_up?: boolean | null;
            /**
             * Deliver
             * @default local
             */
            deliver: string;
            /** Failure Deliver */
            failure_deliver?: string | null;
            /** Grace Minutes */
            grace_minutes?: number | string | null;
            /** Model */
            model?: string | null;
            /** Name */
            name: string;
            /**
             * Paused
             * @default false
             */
            paused: boolean;
            /** Paused Reason */
            paused_reason?: string | null;
            /** Prompt */
            prompt: string;
            /** Provider */
            provider?: string | null;
            /** Repeat */
            repeat?: number | null;
            /** Schedule */
            schedule: string;
            /** Skill */
            skill?: string | null;
            /** Skills */
            skills?: string[] | null;
            /**
             * Timezone
             * @default UTC
             */
            timezone: string;
            /** Workdir */
            workdir?: string | null;
        };
        /** HermesJobPatchRequest */
        HermesJobPatchRequest: {
            /** Catch Up */
            catch_up?: boolean | null;
            /** Deliver */
            deliver?: string | null;
            /** Enabled */
            enabled?: boolean | null;
            /** Failure Deliver */
            failure_deliver?: string | null;
            /** Grace Minutes */
            grace_minutes?: number | string | null;
            /** Model */
            model?: string | null;
            /** Name */
            name?: string | null;
            /** Paused Reason */
            paused_reason?: string | null;
            /** Prompt */
            prompt?: string | null;
            /** Provider */
            provider?: string | null;
            /** Repeat */
            repeat?: number | string | null;
            /** Schedule */
            schedule?: string | null;
            /** Skill */
            skill?: string | null;
            /** Skills */
            skills?: string[] | null;
            /** Timezone */
            timezone?: string | null;
            /** Workdir */
            workdir?: string | null;
        };
        /** HermesJobRunRequest */
        HermesJobRunRequest: {
            /** Prompt */
            prompt?: string | null;
        };
        /** HermesRunApprovalControl */
        HermesRunApprovalControl: {
            /** Choices */
            choices: ("once" | "session" | "always" | "deny")[];
            /** Command */
            command: string;
            /** Description */
            description: string;
            /** Execution Generation */
            execution_generation: number;
            /**
             * Kind
             * @constant
             */
            kind: "approval";
            /** Prompt Id */
            prompt_id: string;
        };
        /** HermesRunApprovalEvent */
        HermesRunApprovalEvent: {
            /** Allow Permanent */
            allow_permanent: boolean;
            /** Allow Session */
            allow_session: boolean;
            /** Choices */
            choices: ("once" | "session" | "always" | "deny")[];
            /** Description */
            description: string;
            /**
             * Event
             * @constant
             */
            event: "approval.request";
            /** Execution Generation */
            execution_generation: number;
            /** Pattern Key */
            pattern_key: string;
            /** Request Id */
            request_id: string;
            /** Run Id */
            run_id: string;
            /** Scope */
            scope: string;
            /** Smart Denied */
            smart_denied: boolean;
            /** Timestamp */
            timestamp: number;
        };
        /**
         * HermesRunApprovalRequest
         * @description Owner decision for a pending, narrowly scoped run approval.
         */
        HermesRunApprovalRequest: {
            /** Choice */
            choice?: ("once" | "session" | "always" | "deny") | null;
            /** Decision */
            decision?: ("once" | "session" | "always" | "deny") | null;
            /** Execution Generation */
            execution_generation: number;
            /** Request Id */
            request_id: string;
        };
        /** HermesRunApprovalResponse */
        HermesRunApprovalResponse: {
            /**
             * Accepted
             * @default true
             * @constant
             */
            accepted: true;
            /**
             * Choice
             * @enum {string}
             */
            choice: "once" | "session" | "always" | "deny";
            /**
             * Decision
             * @enum {string}
             */
            decision: "once" | "session" | "always" | "deny";
            /**
             * Object
             * @default hermes.run.approval_response
             * @constant
             */
            object: "hermes.run.approval_response";
            /** Request Id */
            request_id: string;
            /** Run Id */
            run_id: string;
            /**
             * Status
             * @default queued
             * @constant
             */
            status: "queued";
        };
        /** HermesRunClarificationControl */
        HermesRunClarificationControl: {
            /** Choices */
            choices: string[];
            /** Execution Generation */
            execution_generation: number;
            /**
             * Kind
             * @constant
             */
            kind: "clarify";
            /**
             * Multi Select
             * @default false
             * @constant
             */
            multi_select: false;
            /** Prompt Id */
            prompt_id: string;
            /** Question */
            question: string;
        };
        /** HermesRunClarificationEvent */
        HermesRunClarificationEvent: {
            /** Choices */
            choices: string[];
            /**
             * Event
             * @constant
             */
            event: "clarify.request";
            /** Execution Generation */
            execution_generation: number;
            /**
             * Multi Select
             * @default false
             * @constant
             */
            multi_select: false;
            /** Prompt Id */
            prompt_id: string;
            /** Question */
            question: string;
            /** Run Id */
            run_id: string;
            /** Timestamp */
            timestamp: number;
        };
        /**
         * HermesRunClarifyRequest
         * @description Owner response for one durable clarification request.
         */
        HermesRunClarifyRequest: {
            /** Answer */
            answer: string;
            /** Execution Generation */
            execution_generation: number;
            /** Request Id */
            request_id: string;
        };
        /** HermesRunClarifyResponse */
        HermesRunClarifyResponse: {
            /**
             * Accepted
             * @default true
             * @constant
             */
            accepted: true;
            /**
             * Object
             * @default hermes.run.clarification_response
             * @constant
             */
            object: "hermes.run.clarification_response";
            /** Request Id */
            request_id: string;
            /** Run Id */
            run_id: string;
            /**
             * Status
             * @default queued
             * @constant
             */
            status: "queued";
        };
        /** HermesRunStatusResponse */
        HermesRunStatusResponse: {
            approval?: components["schemas"]["HermesRunApprovalEvent"] | null;
            clarification?: components["schemas"]["HermesRunClarificationEvent"] | null;
            /** Created At */
            created_at: string;
            /** Error */
            error?: string | null;
            /** Model */
            model: string | null;
            /**
             * Object
             * @default hermes.run
             * @constant
             */
            object: "hermes.run";
            /** Output */
            output?: string | null;
            /** Pending Controls */
            pending_controls?: (components["schemas"]["HermesRunApprovalControl"] | components["schemas"]["HermesRunClarificationControl"])[];
            /** Pending Steer */
            pending_steer?: string | null;
            /** Run Id */
            run_id: string;
            /** Session Id */
            session_id?: string | null;
            /** Status */
            status: string;
            /** Updated At */
            updated_at: string;
            /** Usage */
            usage?: {
                [key: string]: number;
            };
        };
        /**
         * HermesRunSteerRequest
         * @description Text-only steering accepted while a durable run is executing.
         */
        HermesRunSteerRequest: {
            /** Input */
            input?: string | null;
            /** Message */
            message?: string | null;
            /** Text */
            text?: string | null;
        };
        /** HermesRunSteerResponse */
        HermesRunSteerResponse: {
            /**
             * Accepted
             * @default true
             * @constant
             */
            accepted: true;
            /**
             * Object
             * @default hermes.run.steer
             * @constant
             */
            object: "hermes.run.steer";
            /** Run Id */
            run_id: string;
        };
        /**
         * HermesRunSubmitRequest
         * @description Supported text-only subset of the pinned Hermes native run request.
         */
        HermesRunSubmitRequest: {
            /** Input */
            input: string;
            /** Instructions */
            instructions?: string | null;
            /** Model */
            model?: string | null;
            /** Session Id */
            session_id?: string | null;
        };
        /** HermesRunSubmitResponse */
        HermesRunSubmitResponse: {
            /** Replayed */
            replayed: boolean;
            /** Run Id */
            run_id: string;
            /** Status */
            status: string;
        };
        /** HermesSessionAttachmentRecord */
        HermesSessionAttachmentRecord: {
            /** Artifact Id */
            artifact_id: string;
            /** Filename */
            filename: string;
            /** Media Type */
            media_type: string;
            /** Size Bytes */
            size_bytes: number;
        } & {
            [key: string]: unknown;
        };
        /** HermesSessionChatCompletionResponse */
        HermesSessionChatCompletionResponse: {
            /** Message */
            message: {
                [key: string]: unknown;
            };
            /**
             * Object
             * @default hermes.session.chat.completion
             * @constant
             */
            object: "hermes.session.chat.completion";
            /** Runtime */
            runtime: {
                [key: string]: unknown;
            };
            /** Session Id */
            session_id: string;
            /** Status */
            status: string;
            /** Usage */
            usage: {
                [key: string]: number;
            } | null;
            /** Xaa */
            xaa: {
                [key: string]: unknown;
            };
        };
        /**
         * HermesSessionChatRequest
         * @description Text-only asynchronous turn submission for a saved local Hermes session.
         */
        HermesSessionChatRequest: {
            /** Input */
            input?: string | null;
            /** Instructions */
            instructions?: string | null;
            /** Message */
            message?: string | null;
        };
        /** HermesSessionChatSubmitResponse */
        HermesSessionChatSubmitResponse: {
            /** Events Url */
            events_url: string;
            /**
             * Object
             * @default hermes.session.chat.submit
             * @constant
             */
            object: "hermes.session.chat.submit";
            /** Replayed */
            replayed: boolean;
            /** Run Id */
            run_id: string;
            /** Run Status */
            run_status: string;
            /** Session Id */
            session_id: string;
            /**
             * Status
             * @default accepted
             * @constant
             */
            status: "accepted";
        };
        /**
         * HermesSessionCreateRequest
         * @description Supported empty-session subset of Hermes session creation.
         */
        HermesSessionCreateRequest: {
            /** Id */
            id?: string | null;
            /** Model */
            model?: string | null;
            /** Session Id */
            session_id?: string | null;
            /** Title */
            title?: string | null;
        };
        /**
         * HermesSessionDeleteRequest
         * @description Optional revision fence for replay-safe local Hermes session deletion.
         */
        HermesSessionDeleteRequest: {
            /** Expected Generation */
            expected_generation?: string | null;
            /** Expected Revision */
            expected_revision: number;
            /** Request Id */
            request_id: string;
        };
        /**
         * HermesSessionForkRequest
         * @description Supported session fork fields with optional revision-fenced retry identity.
         */
        HermesSessionForkRequest: {
            /** Expected Generation */
            expected_generation?: string | null;
            /** Expected Revision */
            expected_revision?: number | null;
            /** Id */
            id?: string | null;
            /** Request Id */
            request_id?: string | null;
            /** Session Id */
            session_id?: string | null;
            /** Title */
            title?: string | null;
        };
        /** HermesSessionMessagePage */
        HermesSessionMessagePage: {
            /** Data */
            data: components["schemas"]["HermesSessionMessageRecord"][];
            /** Messages */
            messages: components["schemas"]["HermesSessionMessageRecord"][];
            /**
             * Object
             * @constant
             */
            object: "list";
            pagination: components["schemas"]["HermesSessionMessagePagination"];
            /** Session Id */
            session_id: string;
        };
        /** HermesSessionMessagePagination */
        HermesSessionMessagePagination: {
            /** Include Compacted */
            include_compacted?: boolean | null;
            /** Include Protocol */
            include_protocol?: boolean | null;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
            /**
             * Order
             * @enum {string}
             */
            order: "oldest" | "latest";
            /** Returned */
            returned: number;
        } & {
            [key: string]: unknown;
        };
        /** HermesSessionMessageRecord */
        HermesSessionMessageRecord: {
            /** Attachments */
            attachments?: components["schemas"]["HermesSessionAttachmentRecord"][] | null;
            /** Compacted */
            compacted?: boolean | null;
            /** Content */
            content: string;
            /** Id */
            id: number | string;
            /** Protocol Messages */
            protocol_messages?: components["schemas"]["HermesSessionProtocolMessage"][] | null;
            /** Protocol Truncated */
            protocol_truncated?: boolean | null;
            /** Role */
            role: string;
            /** Run Id */
            run_id?: string | null;
            /** Session Id */
            session_id: string;
            /** Timestamp */
            timestamp: string;
            /** Tool Calls */
            tool_calls?: components["schemas"]["HermesSessionProtocolToolCall"][] | null;
        } & {
            [key: string]: unknown;
        };
        /** HermesSessionMessagesAroundPage */
        HermesSessionMessagesAroundPage: {
            /** Messages */
            messages: components["schemas"]["HermesSessionMessageRecord"][];
            pagination: components["schemas"]["HermesSessionMessagesAroundPagination"];
            /** Session Id */
            session_id: string;
        };
        /** HermesSessionMessagesAroundPagination */
        HermesSessionMessagesAroundPagination: {
            /** Has Newer */
            has_newer: boolean;
            /** Has Older */
            has_older: boolean;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
            /**
             * Order
             * @constant
             */
            order: "oldest";
            /** Returned */
            returned: number;
            /** Row Id */
            row_id: number;
            /** Total */
            total: number;
        } & {
            [key: string]: unknown;
        };
        /**
         * HermesSessionMetadataUpdateRequest
         * @description Fenced title, end-reason, and sidebar fields from Hermes metadata updates.
         */
        HermesSessionMetadataUpdateRequest: {
            /** Archived */
            archived?: boolean | null;
            /** End Reason */
            end_reason?: string | null;
            /** Expected Generation */
            expected_generation?: string | null;
            /** Expected Revision */
            expected_revision?: number | null;
            /** Hidden */
            hidden?: boolean | null;
            /** Pinned */
            pinned?: boolean | null;
            /** Request Id */
            request_id?: string | null;
            /** Title */
            title?: string | null;
            /** Unread */
            unread?: boolean | null;
        };
        /**
         * HermesSessionModelLockRequest
         * @description A model lock restricted to a model in X.A.A.'s active provider catalog.
         */
        HermesSessionModelLockRequest: {
            /** Model */
            model?: string | null;
            /** Model Id */
            model_id?: string | null;
            /** Provider */
            provider?: string | null;
            /** Provider Id */
            provider_id?: string | null;
            /**
             * Require Model Lock
             * @default true
             */
            require_model_lock: boolean;
        };
        /** HermesSessionModelLockRequestRoute */
        HermesSessionModelLockRequestRoute: {
            /** Model */
            model: string;
            /** Provider */
            provider: string;
        };
        /** HermesSessionModelLockResponse */
        HermesSessionModelLockResponse: {
            /**
             * Object
             * @default hermes.session.model_lock
             * @constant
             */
            object: "hermes.session.model_lock";
            runtime: components["schemas"]["HermesSessionModelLockRuntime"];
            /** Session Id */
            session_id: string;
        };
        /** HermesSessionModelLockRuntime */
        HermesSessionModelLockRuntime: {
            /** Model */
            model: string;
            /**
             * Model Lock
             * @constant
             */
            model_lock: "accepted";
            /** Provider */
            provider: string;
            requested: components["schemas"]["HermesSessionModelLockRequestRoute"];
            /**
             * Route Source
             * @constant
             */
            route_source: "xaa_active_model_catalog";
        };
        /**
         * HermesSessionOwnerBackfillRequest
         * @description Empty request for the single local-profile legacy-owner repair.
         */
        HermesSessionOwnerBackfillRequest: Record<string, never>;
        /** HermesSessionProtocolFunction */
        HermesSessionProtocolFunction: {
            /** Arguments */
            arguments?: string | null;
            /** Name */
            name?: string | null;
        } & {
            [key: string]: unknown;
        };
        /** HermesSessionProtocolMessage */
        HermesSessionProtocolMessage: {
            /** Content */
            content?: unknown;
            /** Role */
            role: string;
            /** Tool Call Id */
            tool_call_id?: string | null;
            /** Tool Calls */
            tool_calls?: components["schemas"]["HermesSessionProtocolToolCall"][] | null;
        } & {
            [key: string]: unknown;
        };
        /** HermesSessionProtocolToolCall */
        HermesSessionProtocolToolCall: {
            function?: components["schemas"]["HermesSessionProtocolFunction"] | null;
            /** Id */
            id?: string | null;
            /** Type */
            type?: string | null;
        } & {
            [key: string]: unknown;
        };
        /**
         * HermesSessionPruneRequest
         * @description Safe local-session subset of Hermes' filterable prune request.
         */
        HermesSessionPruneRequest: {
            /** Branch Like */
            branch_like?: string | null;
            /** Chat Id */
            chat_id?: string | null;
            /** Chat Type */
            chat_type?: string | null;
            /** Cwd Prefix */
            cwd_prefix?: string | null;
            /**
             * Dry Run
             * @default false
             */
            dry_run: boolean;
            /** End Reason */
            end_reason?: string | null;
            /**
             * Include Archived
             * @default false
             */
            include_archived: boolean;
            /**
             * Include Pinned
             * @default false
             */
            include_pinned: boolean;
            /** Last Active After */
            last_active_after?: string | null;
            /** Last Active Before */
            last_active_before?: string | null;
            /** Max Cost */
            max_cost?: number | string | null;
            /** Max Messages */
            max_messages?: number | null;
            /** Max Tokens */
            max_tokens?: number | null;
            /** Max Tool Calls */
            max_tool_calls?: number | null;
            /** Min Cost */
            min_cost?: number | string | null;
            /** Min Messages */
            min_messages?: number | null;
            /** Min Tokens */
            min_tokens?: number | null;
            /** Min Tool Calls */
            min_tool_calls?: number | null;
            /** Model Like */
            model_like?: string | null;
            /**
             * Older Than Days
             * @default 90
             */
            older_than_days: number | null;
            /** Provider */
            provider?: string | null;
            /** Source */
            source?: "xaa" | null;
            /** Started After */
            started_after?: string | null;
            /** Started Before */
            started_before?: string | null;
            /** Title Like */
            title_like?: string | null;
            /** User Id */
            user_id?: string | null;
        };
        /**
         * HermesSessionResetRequest
         * @description Required mutation identity for revision-fenced local session reset.
         */
        HermesSessionResetRequest: {
            /** Expected Generation */
            expected_generation?: string | null;
            /** Expected Revision */
            expected_revision: number;
            /** Request Id */
            request_id: string;
        };
        /** HermesSessionSearchResponse */
        HermesSessionSearchResponse: {
            /** Results */
            results: components["schemas"]["HermesSessionSearchResult"][];
        };
        /** HermesSessionSearchResult */
        HermesSessionSearchResult: {
            /** Archived */
            archived: boolean;
            /** End Reason */
            end_reason?: string | null;
            /** Ended At */
            ended_at?: string | null;
            /** Hidden */
            hidden: boolean;
            /** Id */
            id: string;
            /** Last Active */
            last_active: number | string;
            /** Lineage Root */
            lineage_root: string;
            /** Message Count */
            message_count: number;
            /** Mode */
            mode?: ("observe" | "workspace") | null;
            /** Model */
            model: string;
            /** Parent Session Id */
            parent_session_id?: string | null;
            /** Pinned */
            pinned: boolean;
            /** Preview */
            preview: string;
            /** Role */
            role?: string | null;
            /** Session Id */
            session_id: string;
            /** Session Started */
            session_started?: string | null;
            /** Snippet */
            snippet: string;
            /**
             * Source
             * @constant
             */
            source: "xaa";
            /** Title */
            title: string;
            /** Unread */
            unread: boolean;
            /** Workspace */
            workspace?: string | null;
        };
        /** InstalledDistribution */
        InstalledDistribution: {
            /** Name */
            name: string;
            /** Supported By Profile */
            supported_by_profile: boolean;
        };
        /** IntegrationFile */
        IntegrationFile: {
            /** Base Sha256 */
            base_sha256: string | null;
            /** Conflict */
            conflict: boolean;
            /** Current Excerpt */
            current_excerpt: string;
            /** Current Excerpt Truncated */
            current_excerpt_truncated: boolean;
            /** Current Sha256 */
            current_sha256: string | null;
            /** Diff */
            diff: string;
            /** Diff Truncated */
            diff_truncated: boolean;
            /** Path */
            path: string;
            /** Proposed Sha256 */
            proposed_sha256: string | null;
            /** Resolution Diff */
            resolution_diff: string;
            /** Resolution Diff Truncated */
            resolution_diff_truncated: boolean;
        };
        /** IntegrationPreview */
        IntegrationPreview: {
            /** Changes */
            changes: components["schemas"]["IntegrationFile"][];
            /** Task Id */
            task_id: string;
        };
        /** IntegrationResolution */
        IntegrationResolution: {
            /**
             * Choice
             * @enum {string}
             */
            choice: "current" | "proposed";
            /** Expected Current Sha256 */
            expected_current_sha256: string | null;
            /** Path */
            path: string;
        };
        /** IrcCredentialRequest */
        IrcCredentialRequest: {
            /** Allowed Accounts */
            allowed_accounts: string[];
            /** Channels */
            channels: string[];
            /** Nickname */
            nickname: string;
            /** Port */
            port: number;
            /** Sasl Account */
            sasl_account: string;
            /**
             * Sasl Password
             * Format: password
             */
            sasl_password: string;
            /** Server */
            server: string;
        };
        /** IrcCredentialStatus */
        IrcCredentialStatus: {
            /** Allowed Accounts */
            allowed_accounts: string[];
            /** Channels */
            channels: string[];
            /** Configured */
            configured: boolean;
            /** Connected */
            connected: boolean;
            /** Deliveries */
            deliveries: {
                [key: string]: number;
            };
            /** Nickname */
            nickname: string | null;
            /** Port */
            port: number | null;
            /** Sasl Account */
            sasl_account: string | null;
            /** Server */
            server: string | null;
            /** Unknown Deliveries */
            unknown_deliveries: components["schemas"]["IrcUnknownDelivery"][];
        };
        /** IrcDeliveryReconciliation */
        IrcDeliveryReconciliation: {
            /**
             * Confirmed Destination Checked
             * @constant
             */
            confirmed_destination_checked: true;
            /**
             * Resolution
             * @enum {string}
             */
            resolution: "delivered" | "retry";
        };
        /** IrcUnknownDelivery */
        IrcUnknownDelivery: {
            /** Message Id */
            message_id: string;
            /** Run Id */
            run_id: string | null;
            /** Updated At */
            updated_at: string;
        };
        /** LMStudioConfigRecord */
        LMStudioConfigRecord: {
            /** Endpoint */
            endpoint: string;
            /** Selected Model */
            selected_model: string | null;
        };
        /** LMStudioCredentialRequest */
        LMStudioCredentialRequest: {
            /**
             * Token
             * Format: password
             */
            token: string;
        };
        /** LMStudioCredentialStatus */
        LMStudioCredentialStatus: {
            /** Configured */
            configured: boolean;
        };
        /** LMStudioEndpointRequest */
        LMStudioEndpointRequest: {
            /** Endpoint */
            endpoint: string;
        };
        /** LMStudioSelectionRequest */
        LMStudioSelectionRequest: {
            /** Model */
            model?: string | null;
        };
        /** LineChannelConfig */
        LineChannelConfig: {
            /** Allowed Group Ids */
            allowed_group_ids?: string[];
            /** Allowed Room Ids */
            allowed_room_ids?: string[];
            /** Allowed User Ids */
            allowed_user_ids: string[];
            /** Channel Access Token */
            channel_access_token?: string | null;
            /**
             * Channel Secret
             * Format: password
             */
            channel_secret: string;
            /**
             * Push Fallback Enabled
             * @default false
             */
            push_fallback_enabled: boolean;
            /**
             * Reply Enabled
             * @default false
             */
            reply_enabled: boolean;
        };
        /** LineChannelStatus */
        LineChannelStatus: {
            /**
             * Allowed Group Count
             * @default 0
             */
            allowed_group_count: number;
            /**
             * Allowed Room Count
             * @default 0
             */
            allowed_room_count: number;
            /** Allowed User Count */
            allowed_user_count: number;
            /** Configured */
            configured: boolean;
            /**
             * Image Ingress Configured
             * @default false
             */
            image_ingress_configured: boolean;
            /**
             * Media Ingress Configured
             * @default false
             */
            media_ingress_configured: boolean;
            /**
             * Push Fallback Enabled
             * @default false
             */
            push_fallback_enabled: boolean;
            /** Reply Delivery Counts */
            reply_delivery_counts?: {
                [key: string]: number;
            };
            /**
             * Reply Enabled
             * @default false
             */
            reply_enabled: boolean;
            /** Unknown Replies */
            unknown_replies?: components["schemas"]["LineUnknownReply"][];
            /**
             * Webhook Path
             * @default /webhooks/line
             */
            webhook_path: string;
        };
        /** LineReplyReconciliationDecision */
        LineReplyReconciliationDecision: {
            /** Confirmed Delivered */
            confirmed_delivered: boolean;
        };
        /** LineUnknownReply */
        LineUnknownReply: {
            /** Event Key */
            event_key: string;
            /** Run Id */
            run_id: string;
            /** Updated At */
            updated_at: string;
        };
        /** LineWebhookReceipt */
        LineWebhookReceipt: {
            /** Accepted Events */
            accepted_events: number;
            /** Ignored Events */
            ignored_events: number;
            /** Runs */
            runs: components["schemas"]["WebhookReceipt"][];
        };
        /** LockedPythonWheel */
        LockedPythonWheel: {
            /** Filename */
            filename: string;
            /** Project Name */
            project_name: string;
            /**
             * Requires Dist
             * @default []
             */
            requires_dist: string[];
            /** Sha256 */
            sha256: string;
            /** Size Bytes */
            size_bytes: number;
            /** Version */
            version: string;
        };
        /** MCPArgumentCompletionRequest */
        MCPArgumentCompletionRequest: {
            /** Argument Name */
            argument_name: string;
            /** Context Arguments */
            context_arguments?: {
                [key: string]: string;
            };
            /**
             * Kind
             * @enum {string}
             */
            kind: "prompt" | "resource_template";
            /** Name */
            name: string;
            /** Value */
            value: string;
        };
        /** MCPConnectResponse */
        MCPConnectResponse: {
            /**
             * State
             * @constant
             */
            state: "connected";
            /** Tools */
            tools: components["schemas"]["MCPToolResponse"][];
        };
        /** MCPPromptPreviewRequest */
        MCPPromptPreviewRequest: {
            /** Arguments */
            arguments?: {
                [key: string]: string;
            };
            /** Name */
            name: string;
        };
        /** MCPReconciliationDecision */
        MCPReconciliationDecision: {
            /** Confirmed External Effect Reviewed */
            confirmed_external_effect_reviewed: boolean;
            /**
             * Resolution
             * @enum {string}
             */
            resolution: "applied" | "not_applied";
        };
        /** MCPReconciliationItem */
        MCPReconciliationItem: {
            /** Call Id */
            call_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "unknown_outcome" | "cancelled_unknown_outcome";
            /** Tool */
            tool: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** MCPResourceReadRequest */
        MCPResourceReadRequest: {
            /** Uri */
            uri: string;
        };
        /** MCPResourceSubscriptionRequest */
        MCPResourceSubscriptionRequest: {
            /** Subscribe */
            subscribe: boolean;
            /** Uri */
            uri: string;
        };
        /** MCPResourceTemplateReadRequest */
        MCPResourceTemplateReadRequest: {
            /** Arguments */
            arguments?: {
                [key: string]: string;
            };
            /** Name */
            name: string;
        };
        /** MCPSecretRequest */
        MCPSecretRequest: {
            /**
             * Value
             * Format: password
             */
            value: string;
        };
        /** MCPServerResourceLimitsRequest */
        MCPServerResourceLimitsRequest: {
            /** Cpu Limit Percent */
            cpu_limit_percent?: number | null;
            /** Memory Limit Mb */
            memory_limit_mb?: number | null;
        };
        /** MCPServerResponse */
        MCPServerResponse: {
            /** Args */
            args: string[];
            /** Command */
            command: string;
            /** Cpu Limit Percent */
            cpu_limit_percent: number | null;
            /** Created At */
            created_at: string;
            /** Cwd */
            cwd: string | null;
            /** Endpoint */
            endpoint: string | null;
            /** Error */
            error: string | null;
            /** Id */
            id: string;
            /** Memory Limit Mb */
            memory_limit_mb: number | null;
            /** Name */
            name: string;
            /** Network Isolation */
            network_isolation: boolean;
            /** Oauth Configured */
            oauth_configured: boolean;
            /** Plugin Backed */
            plugin_backed: boolean;
            /**
             * Protocol Mode
             * @enum {string}
             */
            protocol_mode: "auto" | "legacy";
            /** Roots */
            roots: string[];
            /** Secret Env */
            secret_env: string[];
            /** Secret Env Configured */
            secret_env_configured: {
                [key: string]: boolean;
            };
            /**
             * State
             * @enum {string}
             */
            state: "connected" | "disconnected" | "error";
            /** Tools */
            tools: components["schemas"]["MCPToolResponse"][];
            /**
             * Transport
             * @enum {string}
             */
            transport: "stdio" | "streamable_http";
            /** Trust Environment */
            trust_environment: boolean;
            /** Updated At */
            updated_at: string;
        };
        /** MCPToolPermissionRequest */
        MCPToolPermissionRequest: {
            /**
             * Permission
             * @enum {string}
             */
            permission: "none" | "read" | "write";
            /** Schema Sha256 */
            schema_sha256: string;
        };
        /** MCPToolResponse */
        MCPToolResponse: {
            /** Description */
            description: string | null;
            /** Input Schema */
            input_schema: {
                [key: string]: unknown;
            };
            /** Name */
            name: string;
            /** Output Schema */
            output_schema: {
                [key: string]: unknown;
            } | null;
            /**
             * Permission
             * @enum {string}
             */
            permission: "none" | "read" | "write";
            /** Qualified Name */
            qualified_name: string;
            /** Schema Sha256 */
            schema_sha256: string;
            /** Server Id */
            server_id: string;
            /** Title */
            title: string | null;
            /** Updated At */
            updated_at: string;
        };
        /** MemoryRecord */
        MemoryRecord: {
            /** Confidence */
            confidence: number | null;
            /** Content */
            content: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Kind */
            kind: string;
            /** Provenance */
            provenance: string;
            /** Schema Version */
            schema_version: number;
            /** Scope */
            scope: string;
            /** Source Uri */
            source_uri?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** MergeChannelIdentityLinksRequest */
        MergeChannelIdentityLinksRequest: {
            /**
             * Confirmed
             * @constant
             */
            confirmed: true;
            /** Source Link Id */
            source_link_id: string;
        };
        /** MergeChannelIdentityLinksResponse */
        MergeChannelIdentityLinksResponse: {
            /** Merged Bindings */
            merged_bindings: number;
            /** Retained Source Session Id */
            retained_source_session_id: string;
            /** Shared Session Id */
            shared_session_id: string;
            /** Source Link Id */
            source_link_id: string;
            /** Target Link Id */
            target_link_id: string;
        };
        /** ModelCapabilities */
        ModelCapabilities: {
            /**
             * Trained For Tool Use
             * @default false
             */
            trained_for_tool_use: boolean;
            /**
             * Vision
             * @default false
             */
            vision: boolean;
        };
        /** ModelInfo */
        ModelInfo: {
            capabilities?: components["schemas"]["ModelCapabilities"];
            /** Context Length */
            context_length?: number | null;
            /** Id */
            id: string;
            /** Loaded */
            loaded?: boolean | null;
            /** Loaded Instances */
            loaded_instances?: components["schemas"]["ModelInstanceInfo"][];
            /** Size Bytes */
            size_bytes?: number | null;
        };
        /** ModelInstanceInfo */
        ModelInstanceInfo: {
            /** Context Length */
            context_length?: number | null;
            /** Id */
            id: string;
        };
        /** ModelRequest */
        ModelRequest: {
            /** Context Length */
            context_length?: number | null;
            /** Model */
            model: string;
        };
        /** ModelResourceEstimateResponse */
        ModelResourceEstimateResponse: {
            /** Context Length */
            context_length: number | null;
            /** Estimated Gpu Memory Bytes */
            estimated_gpu_memory_bytes?: number | null;
            /** Estimated Total Memory Bytes */
            estimated_total_memory_bytes?: number | null;
            /**
             * Guardrail
             * @enum {string}
             */
            guardrail: "may_load" | "warning" | "unknown";
            /** Message */
            message: string;
            /** Model */
            model: string;
            /**
             * Status
             * @enum {string}
             */
            status: "estimated" | "unavailable" | "failed";
        };
        /** NpmDependencyLockList */
        NpmDependencyLockList: {
            /** Locks */
            locks: components["schemas"]["NpmDependencyLockRecord"][];
        };
        /** NpmDependencyLockRecord */
        NpmDependencyLockRecord: {
            /** Created At */
            created_at: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "pending_review" | "approved" | "rejected";
            /** Environment Digest */
            environment_digest: string;
            /**
             * Environment Installed
             * @default false
             */
            environment_installed: boolean;
            /** Installed At */
            installed_at?: string | null;
            /** Installed Bytes */
            installed_bytes?: number | null;
            /** Installed File Count */
            installed_file_count?: number | null;
            /** Installed Tree Sha256 */
            installed_tree_sha256?: string | null;
            lock: components["schemas"]["ProcedureNpmDependencyLock"];
            /** Reviewed At */
            reviewed_at: string | null;
            /** Skill Id */
            skill_id: string;
            /** Skill Version */
            skill_version: number;
            /** Source Sha256 */
            source_sha256: string;
            /** Tarballs Present */
            tarballs_present: boolean;
            /**
             * Verified Tarballs
             * @default []
             */
            verified_tarballs: components["schemas"]["NpmVerifiedTarball"][];
        };
        /** NpmLockedPackage */
        NpmLockedPackage: {
            /** Integrity */
            integrity: string;
            /** Name */
            name: string;
            /** Package Path */
            package_path: string;
            /** Resolved Url */
            resolved_url: string;
            /** Version */
            version: string;
        };
        /** NpmRootDependency */
        NpmRootDependency: {
            /** Kind */
            kind: string;
            /** Name */
            name: string;
            /** Version Range */
            version_range: string;
        };
        /** NpmVerifiedTarball */
        NpmVerifiedTarball: {
            /** Archive Sha256 */
            archive_sha256: string;
            /** Archive Size Bytes */
            archive_size_bytes: number;
            /** Expanded Size Bytes */
            expanded_size_bytes: number;
            /** Install Lifecycle Scripts */
            install_lifecycle_scripts: string[];
            /** Integrity */
            integrity: string;
            /** Member Count */
            member_count: number;
            /** Name */
            name: string;
            /** Package Path */
            package_path: string;
            /** Version */
            version: string;
        };
        /** NtfyCredentialRequest */
        NtfyCredentialRequest: {
            /**
             * Publish Token
             * Format: password
             */
            publish_token: string;
            /** Publish Topic */
            publish_topic?: string | null;
            /**
             * Read Token
             * Format: password
             */
            read_token: string;
            /** Server Url */
            server_url: string;
            /** Topic */
            topic: string;
        };
        /** NtfyCredentialStatus */
        NtfyCredentialStatus: {
            /** Configured */
            configured: boolean;
            /** Deliveries */
            deliveries: {
                [key: string]: number;
            };
            /** Publish Topic */
            publish_topic: string | null;
            /** Server Url */
            server_url: string | null;
            /** Topic */
            topic: string | null;
            /** Unknown Deliveries */
            unknown_deliveries: components["schemas"]["NtfyUnknownDelivery"][];
        };
        /** NtfyDeliveryReconciliation */
        NtfyDeliveryReconciliation: {
            /**
             * Confirmed Destination Checked
             * @constant
             */
            confirmed_destination_checked: true;
            /**
             * Resolution
             * @enum {string}
             */
            resolution: "delivered" | "retry";
        };
        /** NtfyUnknownDelivery */
        NtfyUnknownDelivery: {
            /** Message Id */
            message_id: string;
            /** Run Id */
            run_id: string | null;
            /** Updated At */
            updated_at: string;
        };
        /** PendingRunApproval */
        PendingRunApproval: {
            /** Action Summary */
            action_summary: string;
            /** Execution Generation */
            execution_generation: number;
            /**
             * Kind
             * @constant
             */
            kind: "approval";
            /** Request Id */
            request_id: string;
            /**
             * Scope
             * @constant
             */
            scope: "web.search";
        };
        /** PendingRunClarification */
        PendingRunClarification: {
            /** Choices */
            choices?: string[];
            /** Execution Generation */
            execution_generation: number;
            /**
             * Kind
             * @constant
             */
            kind: "clarification";
            /** Question */
            question: string;
            /** Request Id */
            request_id: string;
        };
        /** PermissionGrant */
        PermissionGrant: {
            /**
             * Granted At
             * Format: date-time
             */
            granted_at: string;
            /**
             * Scope
             * @constant
             */
            scope: "web.search";
            /** Session Id */
            session_id?: string | null;
        };
        /** PinnedHermesJobCreateRequest */
        PinnedHermesJobCreateRequest: {
            /** Catch Up */
            catch_up?: boolean | null;
            /**
             * Deliver
             * @default local
             */
            deliver: string;
            /** Failure Deliver */
            failure_deliver?: string | null;
            /** Grace Minutes */
            grace_minutes?: number | string | null;
            /** Model */
            model?: string | null;
            /** Name */
            name: string;
            /**
             * Paused
             * @default false
             */
            paused: boolean;
            /** Paused Reason */
            paused_reason?: string | null;
            /** Prompt */
            prompt: string;
            /** Provider */
            provider?: string | null;
            /** Repeat */
            repeat?: number | null;
            /** Schedule */
            schedule: string;
            /** Skill */
            skill?: string | null;
            /** Skills */
            skills?: string[] | null;
            /**
             * Timezone
             * @default UTC
             */
            timezone: string;
            /** Workdir */
            workdir?: string | null;
        };
        /** PinnedHermesJobRunRequest */
        PinnedHermesJobRunRequest: {
            /** Prompt */
            prompt?: string | null;
        };
        /** PlanRecord */
        PlanRecord: {
            /** Blocked */
            blocked: string[];
            /** Ready */
            ready: string[];
            /** Tasks */
            tasks: components["schemas"]["PlanTaskRecord"][];
        };
        /** PlanTaskRecord */
        PlanTaskRecord: {
            /** Acceptance Criteria */
            acceptance_criteria: string[];
            /** Assigned Role */
            assigned_role: string;
            /** Blocked Reason */
            blocked_reason?: ("token_budget_exhausted_or_unmeasured" | "dependency_failed" | "execution_blocked" | "worker_lost_reconciliation_required" | "prompt_count_mismatch" | "review_evidence_missing" | "task_time_budget_exhausted" | "run_time_budget_exhausted") | null;
            budgets: components["schemas"]["TaskBudgets"];
            /** Dependencies */
            dependencies: string[];
            /** Expected Outputs */
            expected_outputs: string[];
            /** Id */
            id: string;
            /** Identity Name */
            identity_name: string;
            /** Input Artifacts */
            input_artifacts: string[];
            /** Local Id */
            local_id: string;
            /** Model Route */
            model_route: string | null;
            /** Objective */
            objective: string;
            /** Parent Id */
            parent_id?: string | null;
            /** Permission Scope */
            permission_scope: string[];
            resource_usage: components["schemas"]["TaskResourceUsage"];
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "verifying" | "completed" | "failed" | "blocked" | "cancelled";
            /** Workspace */
            workspace: string | null;
        };
        /** PluginDataListing */
        PluginDataListing: {
            /** Package Names */
            package_names: string[];
            /** Root */
            root: string;
        };
        /** PluginDataRemovalResult */
        PluginDataRemovalResult: {
            /** Package Name */
            package_name: string;
            /** Removed */
            removed: boolean;
        };
        /** PluginDiagnostic */
        PluginDiagnostic: {
            /** Message */
            message: string;
            /** Path */
            path: string;
        };
        /** PluginDiscovery */
        PluginDiscovery: {
            /** Diagnostics */
            diagnostics: components["schemas"]["PluginDiagnostic"][];
            /** Packages */
            packages: components["schemas"]["PluginSummary"][];
            /** Root */
            root: string;
        };
        /** PluginDiscoveryRequest */
        PluginDiscoveryRequest: {
            /** Root */
            root: string;
        };
        /** PluginInstallRequest */
        PluginInstallRequest: {
            /** Archive Path */
            archive_path: string;
        };
        /** PluginInstallResult */
        PluginInstallResult: {
            package: components["schemas"]["PluginSummary"];
            /** Root */
            root: string;
        };
        /** PluginMCPImportRequest */
        PluginMCPImportRequest: {
            /** Package Name */
            package_name: string;
            /** Root */
            root: string;
            /** Server Name */
            server_name: string;
        };
        /** PluginRemovalRequest */
        PluginRemovalRequest: {
            /** Package Name */
            package_name: string;
        };
        /** PluginRemovalResult */
        PluginRemovalResult: {
            /** Package Name */
            package_name: string;
            /** Removed */
            removed: boolean;
        };
        /** PluginServer */
        PluginServer: {
            /**
             * Argument Count
             * @default 0
             */
            argument_count: number;
            /** Command Name */
            command_name?: string | null;
            /** Endpoint */
            endpoint?: string | null;
            /**
             * Environment Names
             * @default []
             */
            environment_names: string[];
            /** Name */
            name: string;
            /**
             * Transport
             * @enum {string}
             */
            transport: "stdio" | "streamable_http";
        };
        /** PluginSkill */
        PluginSkill: {
            /** Allowed Tools */
            allowed_tools?: string[];
            /** Category */
            category?: string | null;
            /** Declared Requirements */
            declared_requirements?: {
                [key: string]: unknown;
            };
            /** Description */
            description: string;
            /** Name */
            name: string;
            /** Path */
            path: string;
            /** Requirement Readiness */
            requirement_readiness?: {
                [key: string]: unknown;
            };
            /** Source Sha256 */
            source_sha256: string;
        };
        /** PluginSkillImportRequest */
        PluginSkillImportRequest: {
            /** Expected Source Path */
            expected_source_path?: string | null;
            /** Expected Source Sha256 */
            expected_source_sha256?: string | null;
            /** Package Name */
            package_name: string;
            /** Root */
            root: string;
            /** Skill Name */
            skill_name: string;
        };
        /** PluginSummary */
        PluginSummary: {
            /** Description */
            description: string | null;
            /** Name */
            name: string;
            /** Path */
            path: string;
            /** Servers */
            servers: components["schemas"]["PluginServer"][];
            /** Skills */
            skills: components["schemas"]["PluginSkill"][];
            /** Version */
            version: string | null;
        };
        /** PreferenceRequest */
        PreferenceRequest: {
            /** Content */
            content: string;
        };
        /**
         * ProcedureNpmDependencyLock
         * @description Immutable review record for one imported procedure and Node runtime.
         */
        ProcedureNpmDependencyLock: {
            /**
             * Dev Engine Warnings
             * @default []
             */
            dev_engine_warnings: ("cpu" | "os" | "libc" | "runtime" | "packageManager")[];
            /** Distribution */
            distribution: string;
            /**
             * Engine Warnings
             * @default []
             */
            engine_warnings: ("node" | "npm")[];
            /** Install Links */
            install_links?: boolean | null;
            /** Legacy Peer Deps */
            legacy_peer_deps?: boolean | null;
            /** Lockfile Sha256 */
            lockfile_sha256: string;
            /** Node Arch */
            node_arch?: string | null;
            /** Node Libc */
            node_libc?: ("glibc" | "musl") | null;
            /** Node Version */
            node_version: string;
            /** Npm Version */
            npm_version: string;
            /** Npmrc Sha256 */
            npmrc_sha256?: string | null;
            /** Package Manifest Sha256 */
            package_manifest_sha256: string;
            /** Packages */
            packages: components["schemas"]["NpmLockedPackage"][];
            /**
             * Requirements
             * @default []
             */
            requirements: string[];
            /** Root Dependencies */
            root_dependencies: components["schemas"]["NpmRootDependency"][];
            /** Schema Version */
            schema_version: number;
            /** Skill Id */
            skill_id: string;
            /** Skill Version */
            skill_version: number;
            /** Source Sha256 */
            source_sha256: string;
        };
        /**
         * ProcedurePythonDependencyLock
         * @description Owner-reviewable lock for one immutable skill version and WSL interpreter.
         */
        ProcedurePythonDependencyLock: {
            /**
             * Index Url
             * @default https://pypi.org/simple
             */
            index_url: string;
            /** Requirements */
            requirements: string[];
            /** Schema Version */
            schema_version: number;
            /** Skill Id */
            skill_id: string;
            /** Skill Version */
            skill_version: number;
            /** Source Sha256 */
            source_sha256: string;
            target: components["schemas"]["PythonDependencyTarget"];
            /** Wheels */
            wheels: components["schemas"]["LockedPythonWheel"][];
        };
        /** ProcedureSearchRoot */
        ProcedureSearchRoot: {
            /** Created At */
            created_at: string;
            /** Id */
            id: string;
            /**
             * Root Kind
             * @default external
             * @enum {string}
             */
            root_kind: "external" | "creation_directory" | "trusted_project";
            /** Root Path */
            root_path: string;
            /** Workspace Root */
            workspace_root?: string | null;
        };
        /** ProcedureSearchRootRequest */
        ProcedureSearchRootRequest: {
            /** Root Path */
            root_path: string;
        };
        /** ProjectValidationEvidence */
        ProjectValidationEvidence: {
            /** Argv */
            argv: string[];
            /** Call Id */
            call_id: string;
            /** Exit Code */
            exit_code: number | null;
            /** Matches Current Project */
            matches_current_project: boolean;
            /** Snapshot Sha256 */
            snapshot_sha256: string;
            /** Stderr Artifact Id */
            stderr_artifact_id: string;
            /** Stderr Excerpt */
            stderr_excerpt: string;
            /** Stdout Artifact Id */
            stdout_artifact_id: string;
            /** Stdout Excerpt */
            stdout_excerpt: string;
            /** Succeeded */
            succeeded: boolean;
            /** Termination Reason */
            termination_reason: string;
        };
        /** ProjectValidationRequest */
        ProjectValidationRequest: {
            /** Argv */
            argv: string[];
            /** Expected Revision */
            expected_revision: number;
            /**
             * Max Seconds
             * @default 10
             */
            max_seconds: number;
            /** Request Id */
            request_id: string;
        };
        /** ProjectValidationSuggestion */
        ProjectValidationSuggestion: {
            /** Argv */
            argv: string[];
            /** Label */
            label: string;
            /** Rationale */
            rationale: string;
        };
        /** ProjectValidationSummary */
        ProjectValidationSummary: {
            /** Available */
            available: boolean;
            /** Current Snapshot Sha256 */
            current_snapshot_sha256: string | null;
            /** Evidence */
            evidence: components["schemas"]["ProjectValidationEvidence"][];
            /** Required */
            required: boolean;
            /** Suggestions */
            suggestions?: components["schemas"]["ProjectValidationSuggestion"][];
            /** Unresolved Call Ids */
            unresolved_call_ids?: string[];
        };
        /** PromptCount */
        PromptCount: {
            /** Context Length */
            context_length: number;
            /** Model */
            model: string;
            /** Prompt Tokens */
            prompt_tokens: number;
            /** Sdk Version */
            sdk_version: string;
        };
        /** PromptCountRequest */
        PromptCountRequest: {
            /** Messages */
            messages: components["schemas"]["PromptMessage"][];
            /** Model */
            model: string;
            /** Tools */
            tools?: {
                [key: string]: unknown;
            }[] | null;
        };
        /** PromptMessage */
        PromptMessage: {
            /** Content */
            content?: string | null;
            /**
             * Role
             * @enum {string}
             */
            role: "system" | "user" | "assistant" | "tool";
            /** Tool Call Id */
            tool_call_id?: string | null;
            /** Tool Calls */
            tool_calls?: components["schemas"]["ToolCall"][] | null;
        };
        /** PythonDependencyLockList */
        PythonDependencyLockList: {
            /** Locks */
            locks: components["schemas"]["PythonDependencyLockRecord"][];
        };
        /** PythonDependencyLockRecord */
        PythonDependencyLockRecord: {
            /** Created At */
            created_at: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "pending_review" | "approved" | "rejected";
            /** Environment Digest */
            environment_digest: string;
            /**
             * Environment Installed
             * @default false
             */
            environment_installed: boolean;
            /** Installed At */
            installed_at?: string | null;
            /** Installed Bytes */
            installed_bytes?: number | null;
            /** Installed File Count */
            installed_file_count?: number | null;
            /** Installed Tree Sha256 */
            installed_tree_sha256?: string | null;
            lock: components["schemas"]["ProcedurePythonDependencyLock"];
            /** Reviewed At */
            reviewed_at: string | null;
            /** Skill Id */
            skill_id: string;
            /** Skill Version */
            skill_version: number;
            /** Source Sha256 */
            source_sha256: string;
            /** Wheelhouse Present */
            wheelhouse_present: boolean;
        };
        /** PythonDependencyTarget */
        PythonDependencyTarget: {
            /** Compatible Wheel Tags */
            compatible_wheel_tags: string[];
            /** Distribution */
            distribution: string;
            /** Environment */
            environment: {
                [key: string]: string;
            };
        };
        /** ReadinessRequest */
        ReadinessRequest: {
            /**
             * Backend
             * @default wsl-bubblewrap-v1
             * @enum {string}
             */
            backend: "wsl-bubblewrap-v1" | "windows-appcontainer-v1" | "docker-local-v1" | "ssh-wsl-bubblewrap-v1";
            /** Distribution */
            distribution: string;
            /** Image Reference */
            image_reference?: string | null;
            /** Ssh Identity File */
            ssh_identity_file?: string | null;
        };
        /** ReadinessResult */
        ReadinessResult: {
            /**
             * Backend
             * @default wsl-bubblewrap-v1
             * @enum {string}
             */
            backend: "wsl-bubblewrap-v1" | "windows-appcontainer-v1" | "docker-local-v1" | "ssh-wsl-bubblewrap-v1";
            /**
             * Checked At
             * Format: date-time
             */
            checked_at: string;
            /** Checks */
            checks: string[];
            /** Distribution */
            distribution: string;
            /** Error Code */
            error_code?: ("profile_unavailable" | "unsupported_platform" | "backend_probe_failed" | "probe_busy") | null;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Image Reference */
            image_reference?: string | null;
            policy?: components["schemas"]["ExecutionPolicy"];
            /** Profile Sha256 */
            profile_sha256: string | null;
            /** Ssh Identity File */
            ssh_identity_file?: string | null;
            /**
             * State
             * @enum {string}
             */
            state: "ready" | "unavailable" | "unsupported" | "busy";
        };
        /** RestoreBackupRequest */
        RestoreBackupRequest: {
            /** Bundle Path */
            bundle_path: string;
            /** Destination Parent */
            destination_parent: string;
        };
        /** RevokeChannelIdentityLinkRequest */
        RevokeChannelIdentityLinkRequest: {
            /**
             * Confirmed
             * @constant
             */
            confirmed: true;
        };
        /** RevokeChannelIdentityLinkResponse */
        RevokeChannelIdentityLinkResponse: {
            /** Unlinked Bindings */
            unlinked_bindings: number;
        };
        /** RunEvent */
        RunEvent: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Event Type */
            event_type: string;
            /** Payload */
            payload: {
                [key: string]: unknown;
            };
            /** Sequence */
            sequence: number;
        };
        /** RunHistory */
        RunHistory: {
            /** Items */
            items: components["schemas"]["RunSummary"][];
            /** Next Cursor */
            next_cursor: string | null;
        };
        /** RunLimits */
        RunLimits: {
            /** Frequency Penalty */
            frequency_penalty?: number | null;
            /** Logit Bias */
            logit_bias?: {
                [key: string]: number;
            } | null;
            /** Max Iterations */
            max_iterations: number;
            /** Max Output Tokens */
            max_output_tokens?: number | null;
            /** Max Seconds */
            max_seconds: number;
            /** Max Total Tokens */
            max_total_tokens?: number | null;
            /**
             * Pre Inference Token Reservations
             * @default false
             */
            pre_inference_token_reservations: boolean;
            /** Presence Penalty */
            presence_penalty?: number | null;
            /** Seed */
            seed?: number | null;
            /** Stop Sequences */
            stop_sequences?: string[] | null;
            /** Temperature */
            temperature?: number | null;
            /** Top K */
            top_k?: number | null;
            /** Top P */
            top_p?: number | null;
        };
        /** RunRecord */
        RunRecord: {
            /** Acceptance Criteria */
            acceptance_criteria: string[];
            /**
             * Allow Procedure Drafting
             * @default false
             */
            allow_procedure_drafting: boolean;
            /**
             * Allow Procedure Resource Removal
             * @default false
             */
            allow_procedure_resource_removal: boolean;
            /**
             * Allow Procedure Resource Revision
             * @default false
             */
            allow_procedure_resource_revision: boolean;
            /**
             * Allow Procedure Revision
             * @default false
             */
            allow_procedure_revision: boolean;
            /**
             * Approved Browser
             * @default false
             */
            approved_browser: boolean;
            /**
             * Approved Browser Download
             * @default false
             */
            approved_browser_download: boolean;
            /**
             * Approved Browser Interaction
             * @default false
             */
            approved_browser_interaction: boolean;
            /**
             * Approved Browser Submission
             * @default false
             */
            approved_browser_submission: boolean;
            /** Approved Mcp Sampling Servers */
            approved_mcp_sampling_servers?: string[];
            /** Approved Mcp Tools */
            approved_mcp_tools?: string[];
            /** Approved Web Hosts */
            approved_web_hosts?: string[];
            /**
             * Approved Web Search
             * @default false
             */
            approved_web_search: boolean;
            /**
             * Approved Web Search Persisted
             * @default false
             */
            approved_web_search_persisted: boolean;
            /**
             * Approved Web Search Session
             * @default false
             */
            approved_web_search_session: boolean;
            command_grant?: components["schemas"]["CommandGrant"] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** File Checks */
            file_checks: components["schemas"]["FileContentCheck"][];
            /** Id */
            id: string;
            limits: components["schemas"]["RunLimits"];
            /**
             * Mode
             * @enum {string}
             */
            mode: "observe" | "workspace" | "authorized_automation";
            /** Model */
            model: string | null;
            /** Objective */
            objective: string;
            /** Owner Session Id */
            owner_session_id?: string | null;
            /** Pending Controls */
            pending_controls?: (components["schemas"]["PendingRunClarification"] | components["schemas"]["PendingRunApproval"])[];
            procedure_trial?: components["schemas"]["SkillTrialRecord"] | null;
            /** Revision */
            revision: number;
            /** Started At */
            started_at?: string | null;
            state: components["schemas"]["RunState"];
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Workspace */
            workspace: string | null;
        };
        /** RunReviewDecision */
        RunReviewDecision: {
            /** Confirmed Criteria */
            confirmed_criteria?: number[];
            /**
             * Decision
             * @enum {string}
             */
            decision: "accept" | "reject";
            /** Expected Revision */
            expected_revision: number;
            /**
             * Objective Confirmed
             * @default false
             */
            objective_confirmed: boolean;
            /** Rationale */
            rationale: string;
            /** Validation Call Ids */
            validation_call_ids?: string[];
        };
        /**
         * RunState
         * @enum {string}
         */
        RunState: "queued" | "planning" | "running" | "verifying" | "waiting_for_approval" | "paused" | "blocked" | "completed" | "failed" | "cancelled";
        /** RunSummary */
        RunSummary: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Model */
            model: string | null;
            /** Objective */
            objective: string;
            state: components["schemas"]["RunState"];
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Workspace */
            workspace: string | null;
        };
        /** RunWorkspaceChange */
        RunWorkspaceChange: {
            /** Call Id */
            call_id?: string | null;
            /** Event Sequence */
            event_sequence: number;
            /**
             * Operation
             * @enum {string}
             */
            operation: "created" | "edited" | "deleted";
            /** Path */
            path: string;
            /** Sha256 */
            sha256?: string | null;
            /**
             * Source
             * @default direct
             * @enum {string}
             */
            source: "direct" | "specialist";
            /** Task Id */
            task_id?: string | null;
        };
        /** RunWorkspaceChangesPage */
        RunWorkspaceChangesPage: {
            /** Items */
            items: components["schemas"]["RunWorkspaceChange"][];
            /** Limit */
            limit: number;
            /** Next Offset */
            next_offset?: number | null;
            /** Offset */
            offset: number;
            /** Total */
            total: number;
        };
        /** ScheduleDeliveryDestinationsRequest */
        ScheduleDeliveryDestinationsRequest: {
            /** Email Failure Address */
            email_failure_address?: string | null;
            /** Email User Address */
            email_user_address?: string | null;
            /** Telegram Failure User Id */
            telegram_failure_user_id?: string | null;
            /** Telegram User Id */
            telegram_user_id?: string | null;
        };
        /** ScheduleDeliveryReconciliationRequest */
        ScheduleDeliveryReconciliationRequest: {
            /**
             * Confirmed Destination Checked
             * @constant
             */
            confirmed_destination_checked: true;
            /**
             * Resolution
             * @enum {string}
             */
            resolution: "delivered" | "retry";
        };
        /** ScheduleEnabledRequest */
        ScheduleEnabledRequest: {
            /** Enabled */
            enabled: boolean;
        };
        /** ScheduleExecutionRecord */
        ScheduleExecutionRecord: {
            /** Completed At */
            completed_at: string | null;
            /** Created At */
            created_at: string;
            /** Delivery Attempt Count */
            delivery_attempt_count: number | null;
            /** Delivery Destination */
            delivery_destination: string | null;
            /** Delivery Evidence */
            delivery_evidence: string | null;
            /** Delivery Message Id */
            delivery_message_id: string | null;
            /** Delivery Next Attempt At */
            delivery_next_attempt_at: string | null;
            /** Id */
            id: string;
            /** Occurrence Id */
            occurrence_id: string;
            /** Run Id */
            run_id: string | null;
            /** State */
            state: string;
        };
        /** ScheduleRecord */
        ScheduleRecord: {
            /** Created At */
            created_at: string;
            /** Delivery Destination */
            delivery_destination: string | null;
            /** Enabled */
            enabled: boolean;
            /** Executions */
            executions: components["schemas"]["ScheduleExecutionRecord"][];
            /** Failure Notification Destination */
            failure_notification_destination: string | null;
            /** Id */
            id: string;
            /** Job Id */
            job_id: string | null;
            /** Missed Run Policy */
            missed_run_policy: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "observe" | "authorized_automation";
            /** Name */
            name: string;
            /** Objective */
            objective: string;
            /** Overlap Policy */
            overlap_policy: string;
            /** Quiet Hours */
            quiet_hours: string | null;
            /** Recurrence */
            recurrence: {
                [key: string]: unknown;
            };
            /** Timezone */
            timezone: string;
            /** Updated At */
            updated_at: string;
        };
        /** SkillAsset */
        SkillAsset: {
            /** Content Base64 */
            content_base64: string;
            /** Media Type */
            media_type: string;
            /** Path */
            path: string;
            /** Sha256 */
            sha256: string;
        };
        /** SkillCredentialItem */
        SkillCredentialItem: {
            /** Configured */
            configured: boolean;
            /** Env Name */
            env_name: string;
            /** Required */
            required: boolean;
        };
        /** SkillCredentialRequest */
        SkillCredentialRequest: {
            /**
             * Value
             * Format: password
             */
            value: string;
        };
        /** SkillCredentialStatus */
        SkillCredentialStatus: {
            /** Credential Store Available */
            credential_store_available: boolean;
            /** Credentials */
            credentials: components["schemas"]["SkillCredentialItem"][];
            /** Skill Id */
            skill_id: string;
            /** Version */
            version: number;
        };
        /** SkillDependencyReadinessResult */
        SkillDependencyReadinessResult: {
            /**
             * Checked At
             * Format: date-time
             */
            checked_at: string;
            /** Compatible Wheel Tags */
            compatible_wheel_tags?: string[];
            /** Dependencies */
            dependencies: components["schemas"]["SkillDependencyStatus"][];
            /** Distribution */
            distribution: string;
            /** Error Code */
            error_code?: ("profile_unavailable" | "unsupported_platform" | "sandbox_not_ready" | "probe_busy" | "dependency_probe_failed") | null;
            /** Python Environment */
            python_environment?: {
                [key: string]: string;
            } | null;
            /** Python Version */
            python_version?: string | null;
            /**
             * State
             * @enum {string}
             */
            state: "ready" | "unavailable" | "unsupported" | "busy" | "no_dependencies";
            /** Unverified Dependency Count */
            unverified_dependency_count: number;
        };
        /** SkillDependencyStatus */
        SkillDependencyStatus: {
            /** Installed Version */
            installed_version?: string | null;
            /** Requirement */
            requirement: string;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "missing" | "incompatible" | "not_applicable" | "unchecked";
        };
        /** SkillDisabledDecision */
        SkillDisabledDecision: {
            /** Disabled */
            disabled: boolean;
        };
        /** SkillDraft */
        SkillDraft: {
            /** Assets */
            assets?: components["schemas"]["SkillAsset"][];
            /**
             * Category
             * @default
             */
            category: string;
            /** Content */
            content: string;
            /**
             * Description
             * @default
             */
            description: string;
            /** Name */
            name: string;
            /**
             * Replace Assets
             * @default false
             */
            replace_assets: boolean;
            /** Required Permissions */
            required_permissions: ("workspace.read" | "workspace.write")[];
            /** Required Tools */
            required_tools: components["schemas"]["SkillTool"][];
        };
        /** SkillEvaluation */
        SkillEvaluation: {
            /** Confirmed Criteria */
            confirmed_criteria: number[];
            /** Criteria */
            criteria: string[];
            /** Expected Evaluation Count */
            expected_evaluation_count: number;
            /** Rationale */
            rationale: string;
            /** Trials */
            trials: components["schemas"]["TrialReview"][];
        };
        /** SkillEvidence */
        SkillEvidence: {
            /** Evaluations */
            evaluations: components["schemas"]["EvaluationRecord"][];
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "user" | "model_draft" | "model_revision" | "agent_plugin" | "agent_plugins_v1" | "hermes_skill";
            /** Source */
            source?: {
                [key: string]: string;
            } | null;
            /**
             * State
             * @enum {string}
             */
            state: "candidate" | "evaluated";
        };
        /** SkillLifecycleDecision */
        SkillLifecycleDecision: {
            /**
             * Action
             * @enum {string}
             */
            action: "activate" | "rollback" | "deprecate";
            /** Expected Active Version */
            expected_active_version: number | null;
            /** Expected Latest Version */
            expected_latest_version: number;
            /** Expected Lifecycle Revision */
            expected_lifecycle_revision: number;
            /** Rationale */
            rationale: string;
            /** Target Version */
            target_version?: number | null;
        };
        /** SkillLifecycleEvent */
        SkillLifecycleEvent: {
            /**
             * Action
             * @enum {string}
             */
            action: "activate" | "rollback" | "deprecate";
            /**
             * Actor
             * @constant
             */
            actor: "local-user";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** From Version */
            from_version: number | null;
            /** Rationale */
            rationale: string;
            /** Sequence */
            sequence: number;
            /** Snapshot Sha256 */
            snapshot_sha256: string | null;
            /** To Version */
            to_version: number | null;
        };
        /** SkillNodeRuntimeReadinessRequest */
        SkillNodeRuntimeReadinessRequest: {
            /** Distribution */
            distribution: string;
        };
        /** SkillNodeRuntimeReadinessResult */
        SkillNodeRuntimeReadinessResult: {
            /**
             * Checked At
             * Format: date-time
             */
            checked_at: string;
            /** Distribution */
            distribution: string;
            /** Error Code */
            error_code?: ("profile_unavailable" | "unsupported_platform" | "sandbox_not_ready" | "probe_busy" | "runtime_probe_failed") | null;
            /** Node Arch */
            node_arch?: string | null;
            /** Node Libc */
            node_libc?: ("glibc" | "musl") | null;
            /** Node Version */
            node_version?: string | null;
            /** Npm Available */
            npm_available: boolean;
            /** Npm Version */
            npm_version?: string | null;
            /**
             * State
             * @enum {string}
             */
            state: "ready" | "node_missing" | "unavailable" | "unsupported" | "busy";
        };
        /** SkillPinDecision */
        SkillPinDecision: {
            /** Pinned */
            pinned: boolean;
        };
        /** SkillPythonDependencyCheck */
        SkillPythonDependencyCheck: {
            /** Distribution */
            distribution: string;
        };
        /** SkillPythonDependencyReview */
        SkillPythonDependencyReview: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "approved" | "rejected";
        };
        /** SkillRevision */
        SkillRevision: {
            /** Assets */
            assets?: components["schemas"]["SkillAsset"][];
            /**
             * Category
             * @default
             */
            category: string;
            /** Content */
            content: string;
            /**
             * Description
             * @default
             */
            description: string;
            /** Expected Version */
            expected_version: number;
            /** Name */
            name: string;
            /**
             * Replace Assets
             * @default false
             */
            replace_assets: boolean;
            /** Required Permissions */
            required_permissions: ("workspace.read" | "workspace.write")[];
            /** Required Tools */
            required_tools: components["schemas"]["SkillTool"][];
        };
        /** SkillSummary */
        SkillSummary: {
            /** Active Version */
            active_version: number | null;
            /**
             * Category
             * @default
             */
            category: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Description
             * @default
             */
            description: string;
            /** Disabled */
            disabled: boolean;
            /** Id */
            id: string;
            /** Latest Version */
            latest_version: number;
            /** Lifecycle Revision */
            lifecycle_revision: number;
            /**
             * Lifecycle State
             * @enum {string}
             */
            lifecycle_state: "candidate" | "evaluated" | "active" | "deprecated";
            /** Name */
            name: string;
            /** Pinned */
            pinned: boolean;
            /** Scope Path */
            scope_path?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** SkillTool */
        SkillTool: {
            /** Name */
            name: string;
            /** Version */
            version: string;
        };
        /** SkillTrial */
        SkillTrial: {
            /** Credential Names */
            credential_names?: string[];
            /**
             * Purpose
             * @default evaluation_trial
             * @enum {string}
             */
            purpose: "evaluation_trial" | "active_use";
            /** Skill Id */
            skill_id: string;
            /** Version */
            version: number;
        };
        /** SkillTrialRecord */
        SkillTrialRecord: {
            /** Credential Names */
            credential_names?: string[];
            /** Name */
            name: string;
            /** Npm Environment */
            npm_environment?: {
                [key: string]: string;
            } | null;
            /**
             * Purpose
             * @default evaluation_trial
             * @enum {string}
             */
            purpose: "evaluation_trial" | "active_use";
            /** Python Environment */
            python_environment?: {
                [key: string]: string;
            } | null;
            /** Skill Id */
            skill_id: string;
            /** Snapshot Sha256 */
            snapshot_sha256: string;
            /** Version */
            version: number;
        };
        /** SkillTrialRun */
        SkillTrialRun: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Objective */
            objective: string;
        };
        /** SkillVersion */
        SkillVersion: {
            /** Assets */
            assets?: components["schemas"]["SkillAsset"][];
            /**
             * Category
             * @default
             */
            category: string;
            /** Content */
            content: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Description
             * @default
             */
            description: string;
            evaluation_evidence: components["schemas"]["SkillEvidence"];
            /** Name */
            name: string;
            provenance: components["schemas"]["SkillVersionProvenance"];
            /** Required Permissions */
            required_permissions: string[];
            /** Required Tools */
            required_tools: components["schemas"]["SkillTool"][];
            /** Skill Id */
            skill_id: string;
            /** Version */
            version: number;
        };
        /** SkillVersionProvenance */
        SkillVersionProvenance: {
            /**
             * Actor
             * @enum {string}
             */
            actor: "local-user" | "model" | "legacy";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Operation
             * @enum {string}
             */
            operation: "create" | "import" | "revise" | "model_draft" | "model_revision" | "model_resource_revision" | "model_resource_removal" | "legacy";
            /** Parent Sha256 */
            parent_sha256?: string | null;
            /** Parent Version */
            parent_version?: number | null;
            /** Snapshot Sha256 */
            snapshot_sha256: string;
            /** Source */
            source?: {
                [key: string]: string;
            };
        };
        /** SourcedKnowledgeRequest */
        SourcedKnowledgeRequest: {
            /** Content */
            content: string;
            /** Source Uri */
            source_uri: string;
        };
        /** SpecialistCredentialGrant */
        SpecialistCredentialGrant: {
            /** Credential Names */
            credential_names: string[];
            /**
             * Role
             * @enum {string}
             */
            role: "planner" | "researcher" | "developer" | "reviewer" | "tester" | "executor";
            /** Skill Id */
            skill_id: string;
            /** Version */
            version: number;
        };
        /** SpecialistIdentityRequest */
        SpecialistIdentityRequest: {
            /** Display Name */
            display_name: string;
        };
        /** SpecialistInstructionsRequest */
        SpecialistInstructionsRequest: {
            /** System Instructions */
            system_instructions: string;
        };
        /** SpecialistProcedureChoice */
        SpecialistProcedureChoice: {
            /** Id */
            id: string;
            /** Linked Resource Count */
            linked_resource_count: number;
            /** Name */
            name: string;
            /** Npm Environments */
            npm_environments: components["schemas"]["SpecialistProcedureEnvironment"][];
            /** Python Environments */
            python_environments: components["schemas"]["SpecialistProcedureEnvironment"][];
            /** Required Permissions */
            required_permissions: ("workspace.read" | "workspace.write")[];
            /** Required Tools */
            required_tools: components["schemas"]["SkillTool"][];
            /** Scope Path */
            scope_path: string | null;
            /** Version */
            version: number;
        };
        /** SpecialistProcedureEnvironment */
        SpecialistProcedureEnvironment: {
            /** Distribution */
            distribution: string;
            /** Environment Digest */
            environment_digest: string;
            /** File Count */
            file_count: number;
            /** Installed Bytes */
            installed_bytes: number;
            /** Node Version */
            node_version?: string | null;
            /** Npm Version */
            npm_version?: string | null;
            /** Tree Sha256 */
            tree_sha256: string;
        };
        /** SpecialistProcedureRequest */
        SpecialistProcedureRequest: {
            /** Npm Environment Digest */
            npm_environment_digest?: string | null;
            /** Python Environment Digest */
            python_environment_digest?: string | null;
            /** Skill Id */
            skill_id: string | null;
        };
        /** SpecialistProfileResponse */
        SpecialistProfileResponse: {
            /** Display Name */
            display_name: string;
            /** Model Route */
            model_route: string | null;
            /** Procedure Name */
            procedure_name?: string | null;
            /** Procedure Npm Environment Digest */
            procedure_npm_environment_digest?: string | null;
            /** Procedure Python Environment Digest */
            procedure_python_environment_digest?: string | null;
            /** Procedure Skill Id */
            procedure_skill_id?: string | null;
            /** Procedure Version */
            procedure_version?: number | null;
            /** Role */
            role: string;
            /** System Instructions */
            system_instructions: string;
            /** Updated At */
            updated_at: string;
        };
        /** SpecialistRouteRequest */
        SpecialistRouteRequest: {
            /** Model Route */
            model_route: string | null;
        };
        /** SystemResourceSnapshot */
        SystemResourceSnapshot: {
            /** Accelerator Telemetry Available */
            accelerator_telemetry_available: boolean;
            /** Cpu Percent */
            cpu_percent: number | null;
            /** Disk Free Bytes */
            disk_free_bytes: number | null;
            /** Disk Total Bytes */
            disk_total_bytes: number | null;
            /** Gpu Devices */
            gpu_devices: components["schemas"]["GPUResourceSnapshot"][];
            /** Logical Processors */
            logical_processors: number;
            /** Memory Available Bytes */
            memory_available_bytes: number | null;
            /** Memory Total Bytes */
            memory_total_bytes: number | null;
            /** Memory Used Percent */
            memory_used_percent: number | null;
            /** Platform */
            platform: string;
            /** Queue Active */
            queue_active: boolean;
            /** Queue Max Pending */
            queue_max_pending: number;
            /** Queue Max Reserved Weight */
            queue_max_reserved_weight: number;
            /** Queue Other Process Active */
            queue_other_process_active: boolean | null;
            /** Queue Reserved Weight */
            queue_reserved_weight: number;
            /** Queue Waiting */
            queue_waiting: number;
            /** Sampled At */
            sampled_at: string;
        };
        /** TaskBudgets */
        TaskBudgets: {
            /** Frequency Penalty */
            frequency_penalty?: number | null;
            /** Logit Bias */
            logit_bias?: {
                [key: string]: number;
            } | null;
            /** Max Iterations */
            max_iterations: number;
            /** Max Output Tokens */
            max_output_tokens?: number | null;
            /** Max Seconds */
            max_seconds: number;
            /** Max Total Tokens */
            max_total_tokens?: number | null;
            /** Presence Penalty */
            presence_penalty?: number | null;
            /** Seed */
            seed?: number | null;
            /** Stop Sequences */
            stop_sequences?: string[] | null;
            /** Temperature */
            temperature?: number | null;
            /** Top K */
            top_k?: number | null;
            /** Top P */
            top_p?: number | null;
        };
        /** TaskCandidate */
        TaskCandidate: {
            /** Acceptance Criteria */
            acceptance_criteria: string[];
            /** Candidate */
            candidate: string | null;
            /** Evidence */
            evidence: components["schemas"]["TaskEvidence"][];
            /** Expected Outputs */
            expected_outputs?: string[];
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "verifying" | "completed" | "failed" | "blocked" | "cancelled";
            /** Task Id */
            task_id: string;
            /** Validation Evidence */
            validation_evidence?: components["schemas"]["TaskValidationEvidence"][];
            /**
             * Validation Required
             * @default false
             */
            validation_required: boolean;
            /** Workspace Changes */
            workspace_changes?: components["schemas"]["TaskWorkspaceChange"][];
        };
        /** TaskEvidence */
        TaskEvidence: {
            /** Call Id */
            call_id: string;
            /** Excerpt */
            excerpt: string;
            /** Excerpt Truncated */
            excerpt_truncated: boolean;
            /** Path */
            path: string;
            /** Sha256 */
            sha256: string;
        };
        /** TaskRecoverableAction */
        TaskRecoverableAction: {
            /** Journal Call Id */
            journal_call_id: string;
            /** Mcp Tool */
            mcp_tool?: string | null;
            /** Model Call Id */
            model_call_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "intended" | "completed" | "failed";
            /**
             * Tool Name
             * @enum {string}
             */
            tool_name: "workspace.read_file" | "workspace.list_directory" | "workspace.write_file" | "workspace.create_file" | "workspace.delete_file" | "review_dependency_file" | "review_dependency_output" | "web.fetch" | "web.search" | "browser.run" | "mcp.call";
        };
        /** TaskRecoverableCommand */
        TaskRecoverableCommand: {
            /** Argv */
            argv: string[];
            /** Journal Call Id */
            journal_call_id: string;
            /** Model Call Id */
            model_call_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "intended" | "completed" | "failed";
        };
        /** TaskRecoveryDecision */
        TaskRecoveryDecision: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "resume" | "review_candidate" | "fail";
        };
        /** TaskRecoverySummary */
        TaskRecoverySummary: {
            /** Candidate */
            candidate: string | null;
            /** Candidate Reviewable */
            candidate_reviewable: boolean;
            /** Consumed Iterations */
            consumed_iterations: number;
            /** Pending Model Tool Calls */
            pending_model_tool_calls: {
                [key: string]: string | null;
            }[];
            /** Recoverable Commands */
            recoverable_commands: components["schemas"]["TaskRecoverableCommand"][];
            /** Recoverable Task Actions */
            recoverable_task_actions: components["schemas"]["TaskRecoverableAction"][];
            /** Reserved Tokens */
            reserved_tokens: number;
            /** Resume From Start */
            resume_from_start: boolean;
            /** Run Measured Tokens */
            run_measured_tokens: number;
            /** Safe To Resume */
            safe_to_resume: boolean;
            /** Saved Tool Results */
            saved_tool_results: number;
            /**
             * Status
             * @constant
             */
            status: "blocked";
            /** Task Id */
            task_id: string;
            /** Unresolved Tool Calls */
            unresolved_tool_calls: number;
        };
        /** TaskResourceUsage */
        TaskResourceUsage: {
            /** Elapsed Seconds */
            elapsed_seconds: number;
            /** Inference Attempts */
            inference_attempts: number;
            /** Iterations Remaining */
            iterations_remaining: number;
            /** Measured Tokens */
            measured_tokens: number;
            /** Seconds Remaining */
            seconds_remaining: number;
            /** Tokens Remaining */
            tokens_remaining?: number | null;
            /** Usage Measured */
            usage_measured: boolean;
        };
        /** TaskReviewDecision */
        TaskReviewDecision: {
            /**
             * Changes Confirmed
             * @default false
             */
            changes_confirmed: boolean;
            /** Confirmed Criteria */
            confirmed_criteria?: number[];
            /**
             * Decision
             * @enum {string}
             */
            decision: "accept" | "reject";
            /** Evidence Call Ids */
            evidence_call_ids?: string[];
            /** Rationale */
            rationale: string;
            /** Resolutions */
            resolutions?: components["schemas"]["IntegrationResolution"][];
            /** Validation Call Ids */
            validation_call_ids?: string[];
        };
        /** TaskValidationEvidence */
        TaskValidationEvidence: {
            /** Argv */
            argv: string[];
            /** Call Id */
            call_id: string;
            /** Exit Code */
            exit_code: number | null;
            /** Matches Current Private Tree */
            matches_current_private_tree: boolean;
            /** Snapshot Sha256 */
            snapshot_sha256: string;
            /** Stderr Artifact Id */
            stderr_artifact_id: string;
            /** Stderr Excerpt */
            stderr_excerpt: string;
            /** Stdout Artifact Id */
            stdout_artifact_id: string;
            /** Stdout Excerpt */
            stdout_excerpt: string;
            /** Succeeded */
            succeeded: boolean;
            /** Termination Reason */
            termination_reason: string;
        };
        /** TaskWorkspaceChange */
        TaskWorkspaceChange: {
            /** Base Sha256 */
            base_sha256: string | null;
            /** Diff */
            diff: string;
            /** Diff Truncated */
            diff_truncated: boolean;
            /** Path */
            path: string;
            /** Proposed Sha256 */
            proposed_sha256: string | null;
        };
        /** TelegramAllowedGroupsRequest */
        TelegramAllowedGroupsRequest: {
            /** Allowed Group Ids */
            allowed_group_ids: string[];
        };
        /** TelegramCredentialRequest */
        TelegramCredentialRequest: {
            /**
             * Token
             * Format: password
             */
            token: string;
        };
        /** TelegramCredentialStatus */
        TelegramCredentialStatus: {
            /** Allowed Group Ids */
            allowed_group_ids: string[];
            /** Bot Username */
            bot_username?: string | null;
            /** Configured */
            configured: boolean;
            /** Deliveries */
            deliveries: {
                [key: string]: number;
            };
            /** Linked Users */
            linked_users: number;
            /** Processed Updates */
            processed_updates: number;
            /** Unknown Deliveries */
            unknown_deliveries: components["schemas"]["TelegramUnknownDelivery"][];
        };
        /** TelegramDeliveryReconciliation */
        TelegramDeliveryReconciliation: {
            /**
             * Confirmed Destination Checked
             * @constant
             */
            confirmed_destination_checked: true;
            /**
             * Resolution
             * @enum {string}
             */
            resolution: "delivered" | "retry";
        };
        /** TelegramLinkRevocation */
        TelegramLinkRevocation: {
            /** Linked Users */
            linked_users: number;
            /** Revoked Users */
            revoked_users: number;
        };
        /** TelegramLinkedUser */
        TelegramLinkedUser: {
            /** User Id */
            user_id: string;
        };
        /** TelegramLinkedUsersRecord */
        TelegramLinkedUsersRecord: {
            /** Bot Account Id */
            bot_account_id: string | null;
            /** Users */
            users: components["schemas"]["TelegramLinkedUser"][];
        };
        /** TelegramPairingCode */
        TelegramPairingCode: {
            /** Code */
            code: string;
            /** Expires At */
            expires_at: string;
        };
        /** TelegramUnknownDelivery */
        TelegramUnknownDelivery: {
            /** Chat Id */
            chat_id: string | null;
            /** Run Id */
            run_id: string | null;
            /** Topic Id */
            topic_id: number;
            /** Update Id */
            update_id: number;
            /** Updated At */
            updated_at: string;
            /** User Id */
            user_id: string | null;
        };
        /** ToolCall */
        ToolCall: {
            function: components["schemas"]["FunctionCall"];
            /** Id */
            id: string;
            /**
             * Type
             * @constant
             */
            type: "function";
        };
        /** TrialReview */
        TrialReview: {
            /** Case Description */
            case_description: string;
            /** Run Id */
            run_id: string;
        };
        /** TrustedProjectSkillRoot */
        TrustedProjectSkillRoot: {
            /** Created At */
            created_at: string;
            /** Id */
            id: string;
            /** Workspace Root */
            workspace_root: string;
        };
        /** TrustedProjectSkillRootRequest */
        TrustedProjectSkillRootRequest: {
            /** Workspace Root */
            workspace_root: string;
        };
        /** UnloadRequest */
        UnloadRequest: {
            /** Instance Id */
            instance_id: string;
        };
        /** UsageReport */
        UsageReport: {
            /** Completion Tokens */
            completion_tokens: number;
            /** Inference Attempts */
            inference_attempts: number;
            /** Outstanding Reservations */
            outstanding_reservations: number;
            /** Outstanding Reserved Tokens */
            outstanding_reserved_tokens: number;
            /** Prompt Tokens */
            prompt_tokens: number;
            /** Total Tokens */
            total_tokens: number;
            /** Unmeasured Calls */
            unmeasured_calls: number;
        };
        /** ValidationError */
        ValidationError: {
            /** Context */
            ctx?: Record<string, never>;
            /** Input */
            input?: unknown;
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
        };
        /** WebSearchCredentialRequest */
        WebSearchCredentialRequest: {
            /**
             * Token
             * Format: password
             */
            token: string;
        };
        /** WebSearchDiagnostic */
        WebSearchDiagnostic: {
            /** Reachable */
            reachable: boolean;
            /** Result Count */
            result_count: number;
        };
        /** WebhookChannelStatus */
        WebhookChannelStatus: {
            /** Configured */
            configured: boolean;
        };
        /** WebhookCredentialRecord */
        WebhookCredentialRecord: {
            /** Configured */
            configured: boolean;
            /** Secret */
            secret: string;
        };
        /** WebhookDeliveryReconciliation */
        WebhookDeliveryReconciliation: {
            /**
             * Resolution
             * @enum {string}
             */
            resolution: "confirmed_delivered" | "confirmed_not_delivered";
        };
        /** WebhookDeliveryRecord */
        WebhookDeliveryRecord: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error */
            error: string | null;
            /** Resolution */
            resolution: ("confirmed_delivered" | "confirmed_not_delivered") | null;
            /** Resolved At */
            resolved_at: string | null;
            /** Response Status */
            response_status: number | null;
            /** Route Id */
            route_id: string;
            /** Run Id */
            run_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "awaiting_review" | "pending" | "sending" | "sent" | "unknown" | "failed" | "cancelled";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** WebhookReceipt */
        WebhookReceipt: {
            /** Run Id */
            run_id: string;
            state: components["schemas"]["RunState"];
        };
        /** WebhookRouteCreate */
        WebhookRouteCreate: {
            /** Callback Url */
            callback_url: string;
            /** Id */
            id: string;
            /** Name */
            name: string;
        };
        /** WebhookRouteCredentialRecord */
        WebhookRouteCredentialRecord: {
            /** Callback Url */
            callback_url: string;
            /** Configured */
            configured: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Name */
            name: string;
            /** Secret */
            secret: string;
        };
        /** WebhookRouteRecord */
        WebhookRouteRecord: {
            /** Callback Url */
            callback_url: string;
            /** Configured */
            configured: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Name */
            name: string;
        };
        /** WorkspaceWriteReconciliationDecision */
        WorkspaceWriteReconciliationDecision: {
            /** Confirmed Workspace Inspected */
            confirmed_workspace_inspected: boolean;
        };
        /** WorkspaceWriteReconciliationItem */
        WorkspaceWriteReconciliationItem: {
            /** Call Id */
            call_id: string;
            /** Desired Sha256 */
            desired_sha256: string;
            /** Expected Sha256 */
            expected_sha256: string | null;
            /**
             * Operation
             * @enum {string}
             */
            operation: "create" | "edit" | "delete";
            /** Path */
            path: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    a2a_agent_card__well_known_agent_card_json_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    a2a_jsonrpc_a2a_post: {
        parameters: {
            query?: never;
            header?: {
                authorization?: string | null;
                "X-Hermes-Session-Id"?: string;
                "Idempotency-Key"?: string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    id: string | number;
                    /** @constant */
                    jsonrpc: "2.0";
                    method: string;
                    params: {
                        [key: string]: unknown;
                    };
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_hermes_job_delivery_targets_api_cron_delivery_targets_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: {
                            [key: string]: unknown;
                        }[];
                    };
                };
            };
        };
    };
    list_hermes_jobs_api_cron_jobs_get: {
        parameters: {
            query?: {
                include_disabled?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_pinned_hermes_job_api_cron_jobs_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PinnedHermesJobCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_job_api_cron_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_pinned_cron_job_api_cron_jobs__job_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesCronJobUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_hermes_job_api_cron_jobs__job_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: boolean;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_hermes_job_run_api_cron_jobs__job_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pause_hermes_job_api_cron_jobs__job_id__pause_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_hermes_job_api_cron_jobs__job_id__resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_hermes_job_runs_api_cron_jobs__job_id__runs_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    trigger_pinned_hermes_job_api_cron_jobs__job_id__trigger_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["PinnedHermesJobRunRequest"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_hermes_jobs_api_jobs_get: {
        parameters: {
            query?: {
                include_disabled?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_hermes_job_api_jobs_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesJobCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_job_api_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_hermes_job_api_jobs__job_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: boolean;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_hermes_job_api_jobs__job_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesJobPatchRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_hermes_job_run_api_jobs__job_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pause_hermes_job_api_jobs__job_id__pause_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_hermes_job_api_jobs__job_id__resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_hermes_job_api_jobs__job_id__run_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["HermesJobRunRequest"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_hermes_job_runs_api_jobs__job_id__runs_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_hermes_sessions_api_sessions_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
                title?: string | null;
                source?: string | null;
                sources?: string | null;
                exclude_sources?: string | null;
                cwd_prefix?: string | null;
                full?: boolean;
                include_hidden?: boolean;
                archived?: string;
                min_messages?: number;
                order?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_hermes_session_api_sessions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    bulk_delete_hermes_sessions_api_sessions_bulk_delete_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesBulkDeleteSessionsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_empty_hermes_sessions_api_sessions_empty_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    count_empty_hermes_sessions_api_sessions_empty_count_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: number;
                    };
                };
            };
        };
    };
    import_hermes_sessions_api_sessions_import_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    sessions: (({
                        id: string;
                        messages?: ({
                            content?: string | null;
                            /** @enum {string} */
                            role: "system" | "developer" | "user" | "assistant" | "tool";
                            timestamp?: string;
                            tool_call_id?: string;
                            tool_calls?: {
                                [key: string]: unknown;
                            }[];
                        } & {
                            [key: string]: unknown;
                        })[];
                        model: string;
                        session_id?: string;
                        title?: string;
                    } & {
                        [key: string]: unknown;
                    }) | ({
                        id?: string;
                        messages?: ({
                            content?: string | null;
                            /** @enum {string} */
                            role: "system" | "developer" | "user" | "assistant" | "tool";
                            timestamp?: string;
                            tool_call_id?: string;
                            tool_calls?: {
                                [key: string]: unknown;
                            }[];
                        } & {
                            [key: string]: unknown;
                        })[];
                        model: string;
                        session_id: string;
                        title?: string;
                    } & {
                        [key: string]: unknown;
                    }))[];
                } & {
                    [key: string]: unknown;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    backfill_hermes_session_owners_api_sessions_owner_backfill_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionOwnerBackfillRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    prune_hermes_sessions_api_sessions_prune_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionPruneRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_hermes_sessions_api_sessions_search_get: {
        parameters: {
            query?: {
                q?: string;
                limit?: number;
                source?: string | null;
                sources?: string | null;
                exclude_sources?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesSessionSearchResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_session_stats_api_sessions_stats_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    get_hermes_session_api_sessions__session_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_hermes_session_api_sessions__session_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["HermesSessionDeleteRequest"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_hermes_session_metadata_api_sessions__session_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionMetadataUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    complete_hermes_session_chat_api_sessions__session_id__chat_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionChatRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesSessionChatCompletionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stream_hermes_session_chat_api_sessions__session_id__chat_stream_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionChatRequest"];
            };
        };
        responses: {
            /** @description Durable session chat events over server-sent events. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_hermes_session_chat_api_sessions__session_id__chat_submit_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionChatRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesSessionChatSubmitResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_hermes_session_api_sessions__session_id__export_get: {
        parameters: {
            query?: {
                include_ancestors?: boolean;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    fork_hermes_session_api_sessions__session_id__fork_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionForkRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_session_latest_descendant_api_sessions__session_id__latest_descendant_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_session_messages_api_sessions__session_id__messages_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesSessionMessagePage"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_session_messages_around_api_sessions__session_id__messages_around_get: {
        parameters: {
            query: {
                row_id: number;
                limit?: number;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesSessionMessagesAroundPage"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lock_hermes_session_model_api_sessions__session_id__model_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionModelLockRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesSessionModelLockResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_session_mutation_snapshot_api_sessions__session_id__mutation_snapshot_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reset_hermes_session_api_sessions__session_id__reset_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesSessionResetRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_session_timeline_api_sessions__session_id__timeline_get: {
        parameters: {
            query?: {
                limit?: number;
                after_row_id?: number;
                include_ancestors?: boolean;
                after_session_id?: string | null;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_hermes_session_tool_calls_api_sessions__session_id__tool_calls_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_artifact_artifacts__artifact_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_backup_backups_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
        };
    };
    restore_backup_backups_restore_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RestoreBackupRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    a2a_status_channels_a2a_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: boolean;
                    };
                };
            };
        };
    };
    create_a2a_credential_channels_a2a_credential_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2ACredentialRecord"];
                };
            };
        };
    };
    delete_a2a_credential_channels_a2a_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    a2a_listener_status_channels_a2a_listener_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AListenerStatus"];
                };
            };
        };
    };
    update_a2a_listener_channels_a2a_listener_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["A2AListenerSettings"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AListenerStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_a2a_outbound_tasks_channels_a2a_outbound_tasks_get: {
        parameters: {
            query?: {
                peer_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AOutboundTaskRecord"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_a2a_outbound_task_channels_a2a_outbound_tasks__task_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AOutboundTaskRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_a2a_outbound_task_channels_a2a_outbound_tasks__task_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AOutboundTaskRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_a2a_outbound_peers_channels_a2a_peers_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AOutboundPeerRecord"][];
                };
            };
        };
    };
    create_a2a_outbound_peer_channels_a2a_peers_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["A2AOutboundPeerCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AOutboundPeerRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_a2a_outbound_peer_channels_a2a_peers__peer_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                peer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_a2a_outbound_peer_credential_channels_a2a_peers__peer_id__credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                peer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["A2AOutboundPeerCredential"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AOutboundPeerRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_a2a_outbound_peer_credential_channels_a2a_peers__peer_id__credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                peer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_a2a_outbound_task_channels_a2a_peers__peer_id__tasks_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                peer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["A2AOutboundTaskCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["A2AOutboundTaskRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    email_status_channels_email_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmailCredentialStatus"];
                };
            };
        };
    };
    set_email_credential_channels_email_credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmailCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmailCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_email_credential_channels_email_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmailCredentialStatus"];
                };
            };
        };
    };
    reconcile_email_delivery_channels_email_deliveries__uid_validity___uid__reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                uid_validity: string;
                uid: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmailDeliveryReconciliation"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmailCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_channel_identity_bindings_channels_identity_bindings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChannelIdentityBinding"][];
                };
            };
        };
    };
    create_channel_identity_link_channels_identity_links_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChannelIdentityLinkRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChannelIdentityLinkRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_channel_identity_link_channels_identity_links__link_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                link_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RevokeChannelIdentityLinkRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RevokeChannelIdentityLinkResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    add_channel_identity_link_member_channels_identity_links__link_id__members_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                link_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChannelIdentityLinkMemberRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChannelIdentityLinkMemberResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    merge_channel_identity_links_channels_identity_links__link_id__merge_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                link_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MergeChannelIdentityLinksRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MergeChannelIdentityLinksResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    irc_status_channels_irc_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IrcCredentialStatus"];
                };
            };
        };
    };
    set_irc_credential_channels_irc_credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["IrcCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IrcCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_irc_credential_channels_irc_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IrcCredentialStatus"];
                };
            };
        };
    };
    reconcile_irc_delivery_channels_irc_deliveries__message_id__reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                message_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["IrcDeliveryReconciliation"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IrcCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    line_channel_status_channels_line_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LineChannelStatus"];
                };
            };
        };
    };
    configure_line_channel_channels_line_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LineChannelConfig"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LineChannelStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_line_channel_channels_line_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LineChannelStatus"];
                };
            };
        };
    };
    reconcile_line_reply_channels_line_replies__event_key__reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                event_key: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LineReplyReconciliationDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LineChannelStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ntfy_status_channels_ntfy_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NtfyCredentialStatus"];
                };
            };
        };
    };
    set_ntfy_credential_channels_ntfy_credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NtfyCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NtfyCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_ntfy_credential_channels_ntfy_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NtfyCredentialStatus"];
                };
            };
        };
    };
    reconcile_ntfy_delivery_channels_ntfy_deliveries__message_id__reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                message_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NtfyDeliveryReconciliation"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NtfyCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    telegram_status_channels_telegram_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramCredentialStatus"];
                };
            };
        };
    };
    set_telegram_credential_channels_telegram_credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TelegramCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_telegram_credential_channels_telegram_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramCredentialStatus"];
                };
            };
        };
    };
    reconcile_telegram_delivery_channels_telegram_deliveries__update_id__reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                update_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TelegramDeliveryReconciliation"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_telegram_allowed_groups_channels_telegram_groups_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TelegramAllowedGroupsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_telegram_linked_users_channels_telegram_linked_users_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramLinkedUsersRecord"];
                };
            };
        };
    };
    revoke_telegram_links_channels_telegram_links_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramLinkRevocation"];
                };
            };
        };
    };
    create_telegram_pairing_channels_telegram_pairing_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TelegramPairingCode"];
                };
            };
        };
    };
    webhook_status_channels_webhook_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookChannelStatus"];
                };
            };
        };
    };
    create_webhook_credential_channels_webhook_credential_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookCredentialRecord"];
                };
            };
        };
    };
    delete_webhook_credential_channels_webhook_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookChannelStatus"];
                };
            };
        };
    };
    list_webhook_routes_channels_webhook_routes_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookRouteRecord"][];
                };
            };
        };
    };
    create_webhook_route_channels_webhook_routes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WebhookRouteCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookRouteCredentialRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_webhook_route_channels_webhook_routes__route_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                route_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rotate_webhook_route_credential_channels_webhook_routes__route_id__credential_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                route_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookRouteCredentialRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_acp_chat_sessions_chat_acp_sessions_get: {
        parameters: {
            query: {
                workspace: string;
                mode?: ("observe" | "workspace") | null;
                after?: string;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    }[];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_acp_chat_session_chat_acp_sessions__session_id__delete: {
        parameters: {
            query: {
                model: string;
                workspace: string;
                mode: "observe" | "workspace";
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_acp_chat_session_config_chat_acp_sessions__session_id__config_put: {
        parameters: {
            query: {
                expected_model: string;
                model: string;
                expected_mode: "observe" | "workspace";
                workspace: string;
                mode: "observe" | "workspace";
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    fork_acp_chat_session_chat_acp_sessions__session_id__fork_post: {
        parameters: {
            query: {
                model: string;
                workspace: string;
                mode: "observe" | "workspace";
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_cli_chat_sessions_chat_sessions_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CLIChatSessionSummary"][];
                };
            };
        };
    };
    get_cli_chat_session_chat_sessions__session_id__get: {
        parameters: {
            query?: {
                include_compacted?: boolean;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CLIChatSessionRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ensure_cli_chat_session_chat_sessions__session_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CLIChatSessionSettings"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CLIChatSessionRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_cli_chat_session_chat_sessions__session_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rename_cli_chat_session_chat_sessions__session_id__patch: {
        parameters: {
            query?: {
                include_compacted?: boolean;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CLIChatSessionTitle"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CLIChatSessionRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    append_cli_chat_turn_chat_sessions__session_id__turn_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CLIChatTurnRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CLIChatSessionRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    emergency_stop_emergency_stop_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmergencyStopResult"];
                };
            };
        };
    };
    execution_distributions_execution_distributions_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DistributionInventory"];
                };
            };
        };
    };
    check_execution_readiness_execution_readiness_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReadinessRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReadinessResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_extension_package_data_extensions_packages_data_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginDataListing"];
                };
            };
        };
    };
    remove_extension_package_data_extensions_packages_data_remove_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PluginRemovalRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginDataRemovalResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    discover_extension_packages_extensions_packages_discover_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PluginDiscoveryRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginDiscovery"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_extension_mcp_server_extensions_packages_import_mcp_server_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PluginMCPImportRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_extension_skill_extensions_packages_import_skill_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PluginSkillImportRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    install_extension_package_extensions_packages_install_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PluginInstallRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginInstallResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    discover_installed_extension_packages_extensions_packages_installed_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginDiscovery"];
                };
            };
        };
    };
    remove_extension_package_extensions_packages_remove_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PluginRemovalRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginRemovalResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_skill_create_directory_extensions_skill_create_directory_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProcedureSearchRoot"] | null;
                };
            };
        };
    };
    set_skill_create_directory_extensions_skill_create_directory_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProcedureSearchRootRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProcedureSearchRoot"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_skill_create_directory_extensions_skill_create_directory_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_external_skill_roots_extensions_skill_roots_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProcedureSearchRoot"][];
                };
            };
        };
    };
    add_external_skill_root_extensions_skill_roots_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProcedureSearchRootRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProcedureSearchRoot"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_external_skill_root_extensions_skill_roots__root_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                root_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    scan_external_skill_root_extensions_skill_roots__root_id__scan_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                root_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginDiscovery"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_trusted_project_skill_roots_extensions_trusted_project_skill_roots_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrustedProjectSkillRoot"][];
                };
            };
        };
    };
    trust_project_skill_root_extensions_trusted_project_skill_roots_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrustedProjectSkillRootRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrustedProjectSkillRoot"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_trusted_project_skill_root_extensions_trusted_project_skill_roots__root_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                root_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    scan_trusted_project_skill_root_extensions_trusted_project_skill_roots__root_id__scan_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                root_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PluginDiscovery"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
        };
    };
    list_mcp_servers_mcp_servers_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"][];
                };
            };
        };
    };
    create_mcp_server_mcp_servers_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateMCPServerRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_mcp_server_mcp_servers__server_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    complete_mcp_argument_mcp_servers__server_id__completions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPArgumentCompletionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    connect_mcp_server_mcp_servers__server_id__connect_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPConnectResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    disconnect_mcp_server_mcp_servers__server_id__disconnect_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_mcp_oauth_mcp_servers__server_id__oauth_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_mcp_prompts_mcp_servers__server_id__prompts_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_mcp_prompt_mcp_servers__server_id__prompts_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPPromptPreviewRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_mcp_server_resource_limits_mcp_servers__server_id__resource_limits_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPServerResourceLimitsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: number | null;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_mcp_resource_templates_mcp_servers__server_id__resource_templates_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_mcp_resource_template_mcp_servers__server_id__resource_templates_read_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPResourceTemplateReadRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_mcp_resources_mcp_servers__server_id__resources_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    drain_mcp_resource_notifications_mcp_servers__server_id__resources_notifications_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_mcp_resource_mcp_servers__server_id__resources_read_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPResourceReadRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_mcp_resource_subscription_mcp_servers__server_id__resources_subscription_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPResourceSubscriptionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_mcp_secret_mcp_servers__server_id__secrets__env_name__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
                env_name: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPSecretRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: boolean;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_mcp_secret_mcp_servers__server_id__secrets__env_name__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
                env_name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_mcp_tool_permission_mcp_servers__server_id__tools__tool_name__permission_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
                tool_name: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPToolPermissionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPToolResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_memory_memory_get: {
        parameters: {
            query?: {
                q?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_memory_memory_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreferenceRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_memory_memory_export_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"][];
                };
            };
        };
    };
    create_sourced_knowledge_memory_knowledge_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SourcedKnowledgeRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    edit_sourced_knowledge_memory_knowledge__memory_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                memory_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SourcedKnowledgeRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    edit_memory_memory__memory_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                memory_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreferenceRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_memory_memory__memory_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                memory_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    models_models_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelInfo"][];
                };
            };
        };
    };
    load_model_models_load_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    unload_model_models_unload_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UnloadRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_permission_grants_permissions_grants_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PermissionGrant"][];
                };
            };
        };
    };
    revoke_permission_grant_permissions_grants__scope__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                scope: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_session_permission_grant_permissions_grants__scope__sessions__session_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                scope: string;
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    providers_providers_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    }[];
                };
            };
        };
    };
    brave_search_credential_status_providers_brave_search_credential_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
        };
    };
    set_brave_search_credential_providers_brave_search_credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WebSearchCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_brave_search_credential_providers_brave_search_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
        };
    };
    diagnose_brave_search_providers_brave_search_diagnostics_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebSearchDiagnostic"];
                };
            };
        };
    };
    diagnose_model_providers_diagnostics_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lm_studio_config_providers_lm_studio_config_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioConfigRecord"];
                };
            };
        };
    };
    set_lm_studio_endpoint_providers_lm_studio_config_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LMStudioEndpointRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioConfigRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lm_studio_credential_status_providers_lm_studio_credential_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
        };
    };
    set_lm_studio_credential_providers_lm_studio_credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LMStudioCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_lm_studio_credential_providers_lm_studio_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
        };
    };
    estimate_lm_studio_model_load_providers_lm_studio_model_estimate_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelResourceEstimateResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_lm_studio_model_providers_lm_studio_selection_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LMStudioSelectionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string | null;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    compatible_provider_config_providers_openai_compatible_config_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderConfigRecord"];
                };
            };
        };
    };
    set_compatible_provider_config_providers_openai_compatible_config_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompatibleProviderConfigRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderConfigRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    compatible_provider_credential_status_providers_openai_compatible_credential_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
        };
    };
    set_compatible_provider_credential_providers_openai_compatible_credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LMStudioCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_compatible_provider_credential_providers_openai_compatible_credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
        };
    };
    diagnose_compatible_provider_credential_providers_openai_compatible_credential_diagnostics_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderCredentialDiagnostic"];
                };
            };
        };
    };
    list_compatible_provider_profiles_providers_openai_compatible_profiles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderProfileRecord"][];
                };
            };
        };
    };
    create_compatible_provider_profile_providers_openai_compatible_profiles_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompatibleProviderProfileCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderProfileRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_compatible_provider_profile_providers_openai_compatible_profiles__profile_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                profile_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderProfileDeleteRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_compatible_provider_profile_providers_openai_compatible_profiles__profile_id__config_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                profile_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompatibleProviderConfigRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderProfileRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_compatible_profile_credential_providers_openai_compatible_profiles__profile_id__credential_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                profile_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LMStudioCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_compatible_profile_credential_providers_openai_compatible_profiles__profile_id__credential_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                profile_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LMStudioCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    diagnose_compatible_profile_credential_providers_openai_compatible_profiles__profile_id__credential_diagnostics_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                profile_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompatibleProviderCredentialDiagnostic"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    select_compatible_profile_model_providers_openai_compatible_profiles__profile_id__selection_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                profile_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompatibleProviderSelectionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string | null;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_compatible_provider_model_providers_openai_compatible_selection_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompatibleProviderSelectionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string | null;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    token_count_providers_token_count_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PromptCountRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PromptCount"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_history_runs_get: {
        parameters: {
            query?: {
                limit?: number;
                before?: string | null;
                q?: string;
                scope?: "objective" | "conversation";
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunHistory"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_run_runs_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateRunRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_latest_unfinished_run_runs_latest_unfinished_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunSummary"] | null;
                };
            };
        };
    };
    get_run_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    artifacts_runs__run_id__artifacts_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ArtifactRecord"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_run_runs__run_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_run_events_runs__run_id__events_get: {
        parameters: {
            query?: {
                after?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunEvent"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stream_run_events_runs__run_id__events_stream_get: {
        parameters: {
            query?: {
                after?: number;
            };
            header?: {
                "last-event-id"?: string | null;
            };
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Durable run events over server-sent events. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_run_trajectory_runs__run_id__export_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_mcp_reconciliations_runs__run_id__mcp_reconciliations_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPReconciliationItem"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pause_run_runs__run_id__pause_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_plan_runs__run_id__plan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlanRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dispatch_plan_runs__run_id__plan_dispatch_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_run_runs__run_id__resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_run_runs__run_id__review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RunReviewDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_task_runs__run_id__tasks__task_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlanRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_candidate_runs__run_id__tasks__task_id__candidate_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskCandidate"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_task_integration_runs__run_id__tasks__task_id__integration_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IntegrationPreview"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_task_recovery_runs__run_id__tasks__task_id__recovery_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskRecoverySummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_task_recovery_runs__run_id__tasks__task_id__recovery_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TaskRecoveryDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlanRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    attach_saved_task_action_runs__run_id__tasks__task_id__recovery_actions__model_call_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
                model_call_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskRecoverySummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reconcile_task_command_runs__run_id__tasks__task_id__recovery_commands__model_call_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
                model_call_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskRecoverySummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_candidate_runs__run_id__tasks__task_id__review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TaskReviewDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlanRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reconcile_mcp_effect_runs__run_id__tools__call_id__mcp_reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                call_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPReconciliationDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPReconciliationItem"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_public_tool_result_runs__run_id__tools__call_id__result_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                call_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string | null;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reconcile_workspace_write_not_applied_runs__run_id__tools__call_id__workspace_write_reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                call_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WorkspaceWriteReconciliationDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceWriteReconciliationItem"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_run_usage_runs__run_id__usage_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UsageReport"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_project_validation_runs__run_id__validation_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectValidationSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_project_validation_runs__run_id__validation_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectValidationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectValidationSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reconcile_project_validation_runs__run_id__validation__call_id__reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                call_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectValidationSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_webhook_delivery_runs__run_id__webhook_delivery_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookDeliveryRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reconcile_webhook_delivery_runs__run_id__webhook_delivery_reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WebhookDeliveryReconciliation"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookDeliveryRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_run_workspace_changes_runs__run_id__workspace_changes_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunWorkspaceChangesPage"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_workspace_write_reconciliations_runs__run_id__workspace_write_reconciliations_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceWriteReconciliationItem"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    schedules_schedules_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleRecord"][];
                };
            };
        };
    };
    create_schedule_schedules_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateScheduleRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_schedule_schedules__schedule_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                schedule_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_schedule_schedules__schedule_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                schedule_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_schedule_delivery_destinations_schedules__schedule_id__delivery_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                schedule_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScheduleDeliveryDestinationsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_schedule_enabled_schedules__schedule_id__enabled_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                schedule_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScheduleEnabledRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reconcile_schedule_delivery_schedules__schedule_id__executions__execution_id__delivery_reconcile_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                schedule_id: string;
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScheduleDeliveryReconciliationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    trigger_schedule_now_schedules__schedule_id__run_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string | null;
            };
            path: {
                schedule_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    shutdown_shutdown_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
        };
    };
    skills_skills_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"][];
                };
            };
        };
    };
    create_skill_skills_post: {
        parameters: {
            query?: {
                scope_path?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillDraft"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_skill_skills__skill_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_skill_skills__skill_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_skill_disabled_skills__skill_id__disabled_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillDisabledDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    skill_lifecycle_skills__skill_id__lifecycle_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillLifecycleEvent"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_skill_lifecycle_skills__skill_id__lifecycle_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillLifecycleDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_skill_pin_skills__skill_id__pin_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillPinDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revise_skill_skills__skill_id__versions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillRevision"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    skill_version_skills__skill_id__versions__version__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillVersion"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    skill_credential_status_skills__skill_id__versions__version__credentials_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_skill_credential_skills__skill_id__versions__version__credentials__env_name__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                env_name: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillCredentialRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_skill_credential_skills__skill_id__versions__version__credentials__env_name__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                env_name: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillCredentialStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    evaluate_skill_skills__skill_id__versions__version__evaluations_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillEvaluation"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillVersion"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_skill_package_skills__skill_id__versions__version__export_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/zip": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    check_skill_node_runtime_skills__skill_id__versions__version__node_readiness_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillNodeRuntimeReadinessRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillNodeRuntimeReadinessResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_skill_npm_dependency_locks_skills__skill_id__versions__version__npm_dependency_locks_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NpmDependencyLockList"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_skill_npm_dependency_lock_skills__skill_id__versions__version__npm_dependency_locks_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProcedureNpmDependencyLock"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NpmDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    inspect_skill_npm_dependency_lock_skills__skill_id__versions__version__npm_dependency_locks_inspect_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillPythonDependencyCheck"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProcedureNpmDependencyLock"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    acquire_skill_npm_dependency_tarballs_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__acquire_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NpmDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    install_skill_npm_dependency_environment_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__install_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NpmDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_skill_npm_dependency_environment_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__install_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NpmDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_skill_npm_dependency_lock_skills__skill_id__versions__version__npm_dependency_locks__environment_digest__review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillPythonDependencyReview"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NpmDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_skill_python_dependency_locks_skills__skill_id__versions__version__python_dependency_locks_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PythonDependencyLockList"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_skill_python_dependency_lock_skills__skill_id__versions__version__python_dependency_locks_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProcedurePythonDependencyLock"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PythonDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resolve_skill_python_dependencies_skills__skill_id__versions__version__python_dependency_locks_resolve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillPythonDependencyCheck"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PythonDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    acquire_skill_python_dependency_wheelhouse_skills__skill_id__versions__version__python_dependency_locks__environment_digest__acquire_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PythonDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    install_skill_python_dependency_environment_skills__skill_id__versions__version__python_dependency_locks__environment_digest__install_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PythonDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_skill_python_dependency_environment_skills__skill_id__versions__version__python_dependency_locks__environment_digest__install_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PythonDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_skill_python_dependency_lock_skills__skill_id__versions__version__python_dependency_locks__environment_digest__review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                environment_digest: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillPythonDependencyReview"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PythonDependencyLockRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    check_skill_python_dependencies_skills__skill_id__versions__version__python_readiness_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillPythonDependencyCheck"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillDependencyReadinessResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    eligible_skill_trials_skills__skill_id__versions__version__trials_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                skill_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SkillTrialRun"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_specialist_procedures_specialists_procedures_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpecialistProcedureChoice"][];
                };
            };
        };
    };
    list_specialist_profiles_specialists_profiles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpecialistProfileResponse"][];
                };
            };
        };
    };
    set_specialist_identity_specialists_profiles__role__identity_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SpecialistIdentityRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpecialistProfileResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_specialist_instructions_specialists_profiles__role__instructions_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SpecialistInstructionsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpecialistProfileResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_specialist_memory_specialists_profiles__role__memory_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_specialist_memory_specialists_profiles__role__memory_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreferenceRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryRecord"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_specialist_memory_specialists_profiles__role__memory__memory_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
                memory_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_specialist_procedure_specialists_profiles__role__procedure_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SpecialistProcedureRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpecialistProfileResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_specialist_route_specialists_profiles__role__route_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SpecialistRouteRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpecialistProfileResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    system_resources_system_resources_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SystemResourceSnapshot"];
                };
            };
        };
    };
    openai_compatible_audio_transcription_v1_audio_transcriptions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": {
                    /**
                     * Format: binary
                     * @description One PCM WAV, Ogg/Opus, MP3, or FLAC file, up to 4 MiB.
                     */
                    file: string;
                    /** @enum {string} */
                    model: "whisper-1";
                    /**
                     * @default json
                     * @enum {string}
                     */
                    response_format?: "json" | "text";
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    api_capabilities_v1_capabilities_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiCapabilities"];
                };
            };
        };
    };
    openai_compatible_chat_completion_v1_chat_completions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** Frequency Penalty */
                    frequency_penalty?: number | null;
                    /** Logit Bias */
                    logit_bias?: {
                        [key: string]: number;
                    } | null;
                    /** Max Completion Tokens */
                    max_completion_tokens?: number | null;
                    /** Max Tokens */
                    max_tokens?: number | null;
                    /** Messages */
                    messages: {
                        /** Content */
                        content?: (string | ({
                            /** Text */
                            text: string;
                            /**
                             * Type
                             * @constant
                             */
                            type: "text";
                        } | {
                            /** ChatImageURL */
                            image_url: {
                                /**
                                 * Detail
                                 * @default auto
                                 * @constant
                                 */
                                detail?: "auto";
                                /** Url */
                                url: string;
                            };
                            /**
                             * Type
                             * @constant
                             */
                            type: "image_url";
                        } | {
                            /** ChatFile */
                            file: {
                                /** File Data */
                                file_data?: string | null;
                                /** File Id */
                                file_id?: string | null;
                                /** Filename */
                                filename?: string | null;
                            };
                            /**
                             * Type
                             * @constant
                             */
                            type: "file";
                        })[]) | null;
                        /**
                         * Role
                         * @enum {string}
                         */
                        role: "system" | "developer" | "user" | "assistant" | "tool";
                        /** Tool Call Id */
                        tool_call_id?: string | null;
                        /** Tool Calls */
                        tool_calls?: {
                            [key: string]: unknown;
                        }[] | null;
                    }[];
                    /** Model */
                    model: string;
                    /**
                     * Parallel Tool Calls
                     * @default true
                     */
                    parallel_tool_calls?: boolean;
                    /** Presence Penalty */
                    presence_penalty?: number | null;
                    response_format?: {
                        /** Json Schema */
                        json_schema?: {
                            [key: string]: unknown;
                        } | null;
                        /**
                         * Type
                         * @enum {string}
                         */
                        type: "text" | "json_object" | "json_schema";
                    } | null;
                    /** Seed */
                    seed?: number | null;
                    /** Stop */
                    stop?: string | string[] | null;
                    /**
                     * Stream
                     * @default false
                     */
                    stream?: boolean;
                    stream_options?: {
                        /**
                         * Include Usage
                         * @default false
                         */
                        include_usage?: boolean;
                    } | null;
                    /** Temperature */
                    temperature?: number | null;
                    /**
                     * Tool Choice
                     * @default auto
                     */
                    tool_choice?: ("none" | "auto" | "required") | {
                        /** ChatFunctionChoiceTarget */
                        function: {
                            /** Name */
                            name: string;
                        };
                        /**
                         * Type
                         * @constant
                         */
                        type: "function";
                    };
                    /** Tools */
                    tools?: {
                        /** Function */
                        function: {
                            [key: string]: unknown;
                        };
                        /**
                         * Type
                         * @constant
                         */
                        type: "function";
                    }[] | null;
                    /** Top K */
                    top_k?: number | null;
                    /** Top P */
                    top_p?: number | null;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    openai_files_list_v1_files_get: {
        parameters: {
            query?: {
                after?: string | null;
                limit?: number;
                order?: "asc" | "desc";
                purpose?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    openai_files_create_v1_files_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": {
                    /** Format: binary */
                    file: string;
                    /** @enum {string} */
                    purpose: "user_data";
                };
            };
        };
        responses: {
            /** @description The stored local file metadata. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    openai_files_retrieve_v1_files__file_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                file_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    openai_files_delete_v1_files__file_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                file_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    openai_files_content_v1_files__file_id__content_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                file_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    openai_compatible_models_v1_models_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    openai_compatible_responses_v1_responses_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** Input */
                    input: string | ({
                        /** Content */
                        content: string | ({
                            /** Text */
                            text: string;
                            /**
                             * Type
                             * @constant
                             */
                            type: "input_text";
                        } | {
                            /**
                             * Detail
                             * @default auto
                             * @constant
                             */
                            detail?: "auto";
                            /** Image Url */
                            image_url: string;
                            /**
                             * Type
                             * @constant
                             */
                            type: "input_image";
                        } | {
                            /** File Data */
                            file_data?: string | null;
                            /** File Id */
                            file_id?: string | null;
                            /** Filename */
                            filename?: string | null;
                            /**
                             * Type
                             * @constant
                             */
                            type: "input_file";
                        })[];
                        /**
                         * Role
                         * @enum {string}
                         */
                        role: "system" | "developer" | "user" | "assistant";
                    } | {
                        /** Arguments */
                        arguments: string;
                        /** Call Id */
                        call_id: string;
                        /** Name */
                        name: string;
                        /**
                         * Type
                         * @constant
                         */
                        type: "function_call";
                    } | {
                        /** Call Id */
                        call_id: string;
                        /** Output */
                        output: string;
                        /**
                         * Type
                         * @constant
                         */
                        type: "function_call_output";
                    })[];
                    /** Instructions */
                    instructions?: string | null;
                    /** Max Output Tokens */
                    max_output_tokens?: number | null;
                    /** Model */
                    model: string;
                    /**
                     * Parallel Tool Calls
                     * @default true
                     */
                    parallel_tool_calls?: boolean;
                    /** Previous Response Id */
                    previous_response_id?: string | null;
                    /**
                     * Stream
                     * @default false
                     */
                    stream?: boolean;
                    /** Temperature */
                    temperature?: number | null;
                    text?: {
                        /**
                         * ResponsesTextFormat
                         * @description Supported Responses API text output formats, mapped to the chat contract.
                         */
                        format: {
                            /** Description */
                            description?: string | null;
                            /** Name */
                            name?: string | null;
                            /** Schema */
                            schema?: {
                                [key: string]: unknown;
                            } | null;
                            /** Strict */
                            strict?: boolean | null;
                            /**
                             * Type
                             * @enum {string}
                             */
                            type: "text" | "json_object" | "json_schema";
                        };
                    } | null;
                    /**
                     * Tool Choice
                     * @default auto
                     */
                    tool_choice?: ("none" | "auto" | "required") | {
                        /** Name */
                        name: string;
                        /**
                         * Type
                         * @constant
                         */
                        type: "function";
                    };
                    /** Tools */
                    tools?: {
                        /**
                         * Description
                         * @default
                         */
                        description?: string;
                        /** Name */
                        name: string;
                        /** Parameters */
                        parameters?: {
                            [key: string]: unknown;
                        };
                        /**
                         * Strict
                         * @default false
                         */
                        strict?: boolean;
                        /**
                         * Type
                         * @constant
                         */
                        type: "function";
                    }[] | null;
                    /** Top P */
                    top_p?: number | null;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_compat_response_v1_responses__response_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                response_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_compat_response_v1_responses__response_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                response_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_compat_run_v1_runs_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesRunSubmitRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesRunSubmitResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_compat_run_v1_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesRunStatusResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_compat_run_v1_runs__run_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    approve_compat_run_v1_runs__run_id__approval_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesRunApprovalRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesRunApprovalResponse"];
                };
            };
            /** @description Run not found. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Approval request is not pending or is stale. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clarify_compat_run_v1_runs__run_id__clarify_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesRunClarifyRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesRunClarifyResponse"];
                };
            };
            /** @description Run not found. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Clarification request is not pending or is stale. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stream_run_events_v1_runs__run_id__events_get: {
        parameters: {
            query?: {
                after?: number;
            };
            header?: {
                "last-event-id"?: string | null;
            };
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Durable run events over server-sent events. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    steer_compat_run_v1_runs__run_id__steer_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HermesRunSteerRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HermesRunSteerResponse"];
                };
            };
            /** @description Run not found. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Run is not accepting steer input. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stop_compat_run_v1_runs__run_id__stop_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    receive_webhook_webhooks_inbound_post: {
        parameters: {
            query?: never;
            header?: {
                "X-XAA-Timestamp"?: string | null;
                "X-XAA-Event-Id"?: string | null;
                "X-XAA-Signature"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookReceipt"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    receive_line_webhook_webhooks_line_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Line-Signature"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LineWebhookReceipt"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    receive_configured_webhook_webhooks_routes__route_id__post: {
        parameters: {
            query?: never;
            header?: {
                "X-XAA-Timestamp"?: string | null;
                "X-XAA-Event-Id"?: string | null;
                "X-XAA-Signature"?: string | null;
            };
            path: {
                route_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookReceipt"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
