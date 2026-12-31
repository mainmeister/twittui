"""Unit tests for Show Folders download organization feature."""

import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault('TOGA_BACKEND', 'toga_textual')

from twittui_form import TwitTUIForm


class MockTarget:
    """Mock episode object representing a row in the table."""

    def __init__(self, data: dict) -> None:
        self.episode = data.get('number', '100')
        self.title = data.get('title', 'Test Episode')
        self.episode_data = data


class TestShowFolders(unittest.TestCase):
    """Test suite verifying Show Folders checkbox and destination path calculation."""

    def setUp(self) -> None:
        self.form = TwitTUIForm('TestApp', 'org.twit.test')
        self.form.show_combo = MagicMock()
        self.form.show_combo.value = 'Security Now'
        self.form.dest_input = MagicMock()
        self.form.dest_input.value = '/tmp/downloads'
        self.form.show_folders_checkbox = MagicMock()
        self.form.show_folders_checkbox.value = False

    def test_is_show_folders_enabled_from_checkbox(self) -> None:
        """Verify is_show_folders_enabled reflects checkbox value."""
        self.form.show_folders_checkbox.value = True
        self.assertTrue(self.form.is_show_folders_enabled())

        self.form.show_folders_checkbox.value = False
        self.assertFalse(self.form.is_show_folders_enabled())

    def test_is_show_folders_enabled_from_env_var(self) -> None:
        """Verify is_show_folders_enabled falls back to environment variable when checkbox is None."""
        self.form.show_folders_checkbox = None
        with patch.dict(os.environ, {'TWITCLUBSHOWFOLDERS': '1'}):
            self.assertTrue(self.form.is_show_folders_enabled())

        with patch.dict(os.environ, {'TWITCLUBSHOWFOLDERS': '0'}):
            self.assertFalse(self.form.is_show_folders_enabled())

    def test_on_show_folders_change_persists_env(self) -> None:
        """Verify toggling checkbox updates environment and saves setting."""
        saved_settings = {}
        self.form.save_env_setting = lambda k, v: saved_settings.update({k: v})

        self.form.show_folders_checkbox.value = True
        self.form.on_show_folders_change()
        self.assertEqual(os.environ.get('TWITCLUBSHOWFOLDERS'), '1')
        self.assertEqual(saved_settings.get('TWITCLUBSHOWFOLDERS'), '1')

        self.form.show_folders_checkbox.value = False
        self.form.on_show_folders_change()
        self.assertEqual(os.environ.get('TWITCLUBSHOWFOLDERS'), '0')
        self.assertEqual(saved_settings.get('TWITCLUBSHOWFOLDERS'), '0')

    def test_get_show_folder_name_from_episode_data(self) -> None:
        """Verify show folder name is extracted from episode data."""
        target = MockTarget({
            'show_name': 'This Week in Tech',
            'title': 'TWiT 1000',
            'number': '1000'
        })
        self.assertEqual(self.form.get_show_folder_name(target), 'This Week in Tech')

    def test_get_show_folder_name_from_show_combo(self) -> None:
        """Verify show folder name falls back to selected combo box show."""
        target = MockTarget({
            'title': 'Episode 50',
            'number': '50'
        })
        self.form.show_combo.value = 'MacBreak Weekly'
        self.assertEqual(self.form.get_show_folder_name(target), 'MacBreak Weekly')

    def test_get_show_folder_name_sanitizes_illegal_characters(self) -> None:
        """Verify illegal filesystem characters are removed from show folder names."""
        target = MockTarget({
            'show_name': 'TWiT: Live / Special <Show> & *Events*?',
            'title': 'Special Event'
        })
        folder_name = self.form.get_show_folder_name(target)
        self.assertNotIn(':', folder_name)
        self.assertNotIn('/', folder_name)
        self.assertNotIn('<', folder_name)
        self.assertNotIn('>', folder_name)
        self.assertNotIn('*', folder_name)
        self.assertNotIn('?', folder_name)

    def test_get_target_destination_folder_when_disabled(self) -> None:
        """When Show Folders is disabled, destination is the base folder."""
        self.form.show_folders_checkbox.value = False
        target = MockTarget({'show_name': 'Security Now'})
        self.assertEqual(self.form.get_target_destination_folder(target), '/tmp/downloads')

    def test_get_target_destination_folder_when_enabled(self) -> None:
        """When Show Folders is enabled, destination includes the show subfolder."""
        self.form.show_folders_checkbox.value = True
        target = MockTarget({'show_name': 'Security Now'})
        expected = os.path.join('/tmp/downloads', 'Security Now')
        self.assertEqual(self.form.get_target_destination_folder(target), expected)

    def test_download_episodes_batch_saves_into_show_folder(self) -> None:
        """Verify download_episodes_batch saves into show folder and creates it."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.dest_input.value = tmp_dir
            self.form.show_folders_checkbox.value = True

            target = MockTarget({
                'show_name': 'Ask The Tech Guys',
                'title': 'Episode 2000',
                'number': '2000',
                'media_url': 'https://twit.tv/ep2000.mp4'
            })
            target.selected_media_url = 'https://twit.tv/ep2000.mp4'

            downloaded_paths = []

            def mock_download(url, dest_path, block_size, progress_callback=None, expected_size=None):
                downloaded_paths.append(dest_path)
                with open(dest_path, 'wb') as f:
                    f.write(b"data")
                return True

            self.form.download_episode_file = mock_download
            self.form.determine_download_filename = lambda t, u: "Ask The Tech Guys 2000.mp4"

            self.form.download_episodes_batch([target])

            self.assertEqual(len(downloaded_paths), 1)
            expected_folder = os.path.join(tmp_dir, 'Ask The Tech Guys')
            expected_file = os.path.join(expected_folder, 'Ask The Tech Guys 2000.mp4')
            self.assertEqual(downloaded_paths[0], expected_file)
            self.assertTrue(os.path.isdir(expected_folder))
            self.assertTrue(os.path.isfile(expected_file))

    def test_batch_retries_then_uses_same_type_alternate_format(self) -> None:
        """Retry a failed URL once, then try distinct formats without changing media type."""
        formats = [
            {'id': 'video_hd', 'type': 'video', 'url': 'https://cdn.twit.tv/ep1.mp4', 'size': 1_100_000},
            {'id': 'video_audio', 'type': 'audio', 'url': 'https://cdn.twit.tv/ep1.mp3', 'size': 300_000},
            {'id': 'video_small', 'type': 'video', 'url': 'https://cdn.twit.tv/ep1.webm', 'size': 700_000},
        ]
        target = MockTarget({
            'show_name': 'Security Now',
            'title': 'Security Now 1',
            'number': '1',
            'video_hd': {'mediaUrl': formats[0]['url'], 'size': formats[0]['size']},
            'video_audio': {'mediaUrl': formats[1]['url'], 'size': formats[1]['size']},
            'video_small': {'mediaUrl': formats[2]['url'], 'size': formats[2]['size']},
        })
        target.selected_media_url = formats[0]['url']
        target.selected_resolution = formats[0]['id']
        attempts = []

        def mock_download(url, dest_path, block_size, progress_callback=None, expected_size=None):
            attempts.append((url, os.path.splitext(dest_path)[1], expected_size))
            return url == formats[2]['url']

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.download_episode_file = mock_download
            self.form.get_available_resolutions = lambda target, audio_only=None: formats
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }

            self.form.download_episodes_batch([target], download_snapshot=snapshot)

        self.assertEqual(
            attempts,
            [
                (formats[0]['url'], '.mp4', formats[0]['size']),
                (formats[0]['url'], '.mp4', formats[0]['size']),
                (formats[2]['url'], '.webm', formats[2]['size']),
            ],
        )
        self.form.show_download_complete_dialog.assert_called_once()
        self.form._show_dialog_threadsafe.assert_not_called()

    def test_batch_uses_largest_available_video_below_selected_resolution(self) -> None:
        """When the requested format is missing, choose the best lower video even if listed later."""
        formats = [
            {'id': 'video_small', 'type': 'video', 'url': 'https://cdn.twit.tv/ep3_small.mp4'},
            {'id': 'video_large', 'type': 'video', 'url': 'https://cdn.twit.tv/ep3_large.mp4'},
        ]
        target = MockTarget({
            'show_name': 'Security Now',
            'title': 'Security Now 3',
            'number': '3',
        })
        attempts = []

        def mock_download(url, dest_path, block_size, progress_callback=None, expected_size=None):
            attempts.append(url)
            return True

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.get_available_resolutions = lambda target, audio_only=None: formats
            self.form.resolve_target_media_url = lambda target, audio_only=None: formats[0]['url']
            self.form.download_episode_file = mock_download
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }

            self.form.download_episodes_batch([target], preferred_resolution='video_hd', download_snapshot=snapshot)

        self.assertEqual(attempts, [formats[1]['url']])
        self.form.show_download_complete_dialog.assert_called_once()

    def test_batch_does_not_fall_up_to_higher_video_resolution(self) -> None:
        """A smaller requested format must not be replaced with a higher-quality video."""
        higher_format = {'id': 'video_hd', 'type': 'video', 'url': 'https://cdn.twit.tv/ep4_hd.mp4'}
        target = MockTarget({'show_name': 'Security Now', 'title': 'Security Now 4', 'number': '4'})

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.get_available_resolutions = lambda target, audio_only=None: [higher_format]
            self.form.resolve_target_media_url = lambda target, audio_only=None: higher_format['url']
            self.form.download_episode_file = MagicMock(return_value=True)
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }

            self.form.download_episodes_batch([target], preferred_resolution='video_small', download_snapshot=snapshot)

        self.form.download_episode_file.assert_not_called()
        self.form.show_download_complete_dialog.assert_not_called()
        self.form._show_dialog_threadsafe.assert_called_once()
        self.assertIn('Security Now 4', self.form._show_dialog_threadsafe.call_args.args[2])

    def test_video_request_converts_audio_only_fallback_and_reports_missing_ffmpeg(self) -> None:
        """Audio is staged privately and a missing FFmpeg converter is reported as incomplete."""
        audio_format = {'id': 'video_audio', 'type': 'audio', 'url': 'https://cdn.twit.tv/ep6.mp3'}
        target = MockTarget({
            'show_name': 'Security Now',
            'title': 'Security Now 6',
            'number': '6',
            'description': 'Episode metadata used for a generated video frame.',
        })
        download_paths = []

        def mock_download(url, dest_path, block_size, progress_callback=None, expected_size=None):
            download_paths.append(dest_path)
            return True

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.get_available_resolutions = lambda target, audio_only=None: [audio_format]
            self.form.download_episode_file = mock_download
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }
            with patch('twittui.downloader.shutil.which', return_value=None):
                self.form.download_episodes_batch(
                    [target], preferred_resolution='video_hd', download_snapshot=snapshot
                )

            self.assertEqual(len(download_paths), 1)
            self.assertEqual(os.path.splitext(download_paths[0])[1], '.mp3')
            self.assertIn('.twittui-audio-video-', download_paths[0])
            self.assertEqual(os.listdir(tmp_dir), [])

        self.form.show_download_complete_dialog.assert_not_called()
        self.form._show_dialog_threadsafe.assert_called_once()
        self.assertIn('ffmpeg was not found', self.form._show_dialog_threadsafe.call_args.args[2])

    def test_audio_video_conversion_honors_existing_cancellation(self) -> None:
        """A cancellation already requested prevents FFmpeg startup and output publication."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form._cancel_download = True
            converted_path, error = self.form._convert_audio_to_video(
                os.path.join(tmp_dir, 'missing.mp3'),
                tmp_dir,
                os.path.join(tmp_dir, 'episode.mp4'),
                {'title': 'Episode'},
            )

            self.assertIsNone(converted_path)
            self.assertEqual(error, 'conversion cancelled')
            self.assertEqual(os.listdir(tmp_dir), [])

    def test_audio_only_choice_is_not_converted_to_video(self) -> None:
        """An explicit audio selection stays audio even when audio-only mode is disabled."""
        audio_format = {'id': 'video_audio', 'type': 'audio', 'url': 'https://cdn.twit.tv/ep5.mp3'}
        target = MockTarget({'show_name': 'Security Now', 'title': 'Security Now 5', 'number': '5'})
        downloaded_extensions = []

        def mock_download(url, dest_path, block_size, progress_callback=None, expected_size=None):
            downloaded_extensions.append(os.path.splitext(dest_path)[1])
            return True

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.get_available_resolutions = lambda target, audio_only=None: [audio_format]
            self.form.download_episode_file = mock_download
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }

            self.form.download_episodes_batch([target], preferred_resolution='video_audio', download_snapshot=snapshot)

        self.assertEqual(downloaded_extensions, ['.mp3'])
        self.form.show_download_complete_dialog.assert_called_once()

    def test_audio_download_fallback_never_uses_video(self) -> None:
        """Audio-only batches may retry and use other audio formats, but never video."""
        formats = [
            {'id': 'video_hd', 'type': 'video', 'url': 'https://cdn.twit.tv/ep2.mp4', 'size': 1_100_000},
            {'id': 'audio', 'type': 'audio', 'url': 'https://cdn.twit.tv/ep2.mp3', 'size': 400_000},
            {'id': 'video_audio', 'type': 'audio', 'url': 'https://cdn.twit.tv/ep2.m4a', 'size': 500_000},
        ]
        target = MockTarget({
            'show_name': 'Security Now',
            'title': 'Security Now 2',
            'number': '2',
            'video_hd': {'mediaUrl': formats[0]['url'], 'size': formats[0]['size']},
            'audio': {'mediaUrl': formats[1]['url'], 'size': formats[1]['size']},
            'video_audio': {'mediaUrl': formats[2]['url'], 'size': formats[2]['size']},
        })
        target.selected_media_url = formats[1]['url']
        target.selected_resolution = formats[1]['id']
        attempts = []

        def mock_download(url, dest_path, block_size, progress_callback=None, expected_size=None):
            attempts.append((url, os.path.splitext(dest_path)[1], expected_size))
            return url == formats[2]['url']

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.download_episode_file = mock_download
            self.form.get_available_resolutions = lambda target, audio_only=None: formats
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': True,
                'worker': self.form,
            }

            self.form.download_episodes_batch([target], download_snapshot=snapshot)

        self.assertEqual(
            attempts,
            [
                (formats[1]['url'], '.mp3', formats[1]['size']),
                (formats[1]['url'], '.mp3', formats[1]['size']),
                (formats[2]['url'], '.m4a', formats[2]['size']),
            ],
        )
        self.form.show_download_complete_dialog.assert_called_once()

    def test_failed_and_missing_episodes_are_reported(self) -> None:
        """An all-failed batch reports episodes instead of silently appearing complete."""
        missing = MockTarget({'show_name': 'Security Now', 'title': 'Missing URL', 'number': '1'})
        failed = MockTarget({
            'show_name': 'Security Now',
            'title': 'Failed Transfer',
            'number': '2',
            'media_url': 'https://cdn.twit.tv/ep2.mp4',
        })
        failed.selected_media_url = 'https://cdn.twit.tv/ep2.mp4'

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.get_available_resolutions = lambda target, audio_only=None: []
            self.form.resolve_target_media_url = lambda target, audio_only=None: None
            self.form.download_episode_file = MagicMock(return_value=False)
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }

            self.form.download_episodes_batch([missing, failed], download_snapshot=snapshot)

        self.assertEqual(self.form.download_episode_file.call_count, 2)
        self.form.show_download_complete_dialog.assert_not_called()
        self.form._show_dialog_threadsafe.assert_called_once()
        dialog_args = self.form._show_dialog_threadsafe.call_args.args
        self.assertEqual(dialog_args[0], 'error')
        self.assertIn('Missing URL', dialog_args[2])
        self.assertIn('Failed Transfer', dialog_args[2])

    def test_show_folder_creation_failure_does_not_save_to_base_folder(self) -> None:
        """A failed show-folder creation is reported instead of using the base folder."""
        target = MockTarget({
            'show_name': 'Security Now',
            'title': 'Episode 1',
            'number': '1',
            'media_url': 'https://cdn.twit.tv/ep1.mp4',
        })
        target.selected_media_url = 'https://cdn.twit.tv/ep1.mp4'

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.download_episode_file = MagicMock(return_value=True)
            self.form.get_show_folder_name = lambda target: 'Security Now'
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()

            def make_directory(path, exist_ok=False):
                if path == tmp_dir:
                    return
                raise OSError('show folder unavailable')

            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': True,
                'audio_only': False,
                'worker': self.form,
            }
            with patch('twittui.downloader.os.makedirs', side_effect=make_directory):
                self.form.download_episodes_batch([target], download_snapshot=snapshot)

        self.form.download_episode_file.assert_not_called()
        self.form.show_download_complete_dialog.assert_not_called()
        self.form._show_dialog_threadsafe.assert_called_once()
        self.assertIn('Episode 1', self.form._show_dialog_threadsafe.call_args.args[2])

    def test_cancelled_transfer_is_not_retried_or_reported_as_failed(self) -> None:
        """Cancellation stops retries and is distinguished from a failed transfer."""
        targets = [
            MockTarget({'show_name': 'Security Now', 'title': 'Episode 1', 'number': '1',
                        'media_url': 'https://cdn.twit.tv/ep1.mp4'}),
            MockTarget({'show_name': 'Security Now', 'title': 'Episode 2', 'number': '2',
                        'media_url': 'https://cdn.twit.tv/ep2.mp4'}),
        ]
        for target in targets:
            target.selected_media_url = target.episode_data['media_url']

        attempts = []

        def cancel_download(*args, **kwargs):
            attempts.append(True)
            self.form._cancel_download = True
            return False

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.download_episode_file = cancel_download
            self.form.get_available_resolutions = lambda target, audio_only=None: []
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }

            self.form.download_episodes_batch(targets, download_snapshot=snapshot)

        self.form.show_download_complete_dialog.assert_not_called()
        self.form._show_dialog_threadsafe.assert_called_once()
        message = self.form._show_dialog_threadsafe.call_args.args[2]
        self.assertIn('Episode 1', message)
        self.assertIn('Episode 2', message)
        self.assertNotIn('Failed:', message)
        self.assertEqual(len(attempts), 1)

    def test_partial_batch_reports_downloaded_count_and_failed_episode(self) -> None:
        """Report successful count and failed episode names when a batch is partially complete."""
        successful = MockTarget({
            'show_name': 'Security Now',
            'title': 'Downloaded Episode',
            'number': '1',
            'media_url': 'https://cdn.twit.tv/ep1.mp4',
        })
        failed = MockTarget({
            'show_name': 'Security Now',
            'title': 'Failed Episode',
            'number': '2',
            'media_url': 'https://cdn.twit.tv/ep2.mp4',
        })
        successful.selected_media_url = successful.episode_data['media_url']
        failed.selected_media_url = failed.episode_data['media_url']

        def mock_download(url, dest_path, block_size, progress_callback=None, expected_size=None):
            return url == successful.episode_data['media_url']

        with tempfile.TemporaryDirectory() as tmp_dir:
            self.form.get_available_resolutions = lambda target, audio_only=None: []
            self.form.download_episode_file = mock_download
            self.form.show_download_complete_dialog = MagicMock()
            self.form._show_dialog_threadsafe = MagicMock()
            snapshot = {
                'base_dest_dir': tmp_dir,
                'block_size': 8192,
                'show_folders': False,
                'audio_only': False,
                'worker': self.form,
            }

            self.form.download_episodes_batch([successful, failed], download_snapshot=snapshot)

        self.form.show_download_complete_dialog.assert_not_called()
        self.form._show_dialog_threadsafe.assert_called_once()
        message = self.form._show_dialog_threadsafe.call_args.args[2]
        self.assertIn('Downloaded: 1 episode(s)', message)
        self.assertIn('Failed Episode', message)


if __name__ == '__main__':
    unittest.main()
