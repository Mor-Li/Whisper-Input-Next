import os
import subprocess
import json
import tempfile
import time

from ..utils.logger import logger
from ..utils.timeout import timeout_decorator


class LocalWhisperProcessor:
    # 类级别的配置参数
    DEFAULT_TIMEOUT = 180  # 秒
    
    def __init__(self):
        # 从环境变量获取whisper.cpp路径和模型路径
        self.whisper_cli_path = os.getenv("WHISPER_CLI_PATH", "/path/to/whisper.cpp/build/bin/whisper-cli")
        self.model_path = os.getenv("WHISPER_MODEL_PATH", "models/ggml-large-v3.bin")
        
        # 检查whisper.cpp可执行文件是否存在
        if not os.path.isfile(self.whisper_cli_path):
            raise FileNotFoundError(f"Whisper CLI 未找到: {self.whisper_cli_path}")
        
        # 检查模型文件是否存在
        # 如果是绝对路径直接使用，否则相对于whisper.cpp根目录
        if os.path.isabs(self.model_path):
            full_model_path = self.model_path
        else:
            # whisper_cli_path: /path/to/whisper.cpp/build/bin/whisper-cli
            # 需要向上3级目录到whisper.cpp根目录
            whisper_root = os.path.dirname(os.path.dirname(os.path.dirname(self.whisper_cli_path)))
            full_model_path = os.path.join(whisper_root, self.model_path)
        
        if not os.path.isfile(full_model_path):
            raise FileNotFoundError(f"Whisper 模型未找到: {full_model_path}")
        
        self.whisper_cli_path = os.path.abspath(self.whisper_cli_path)
        self.model_path = os.path.abspath(full_model_path)
        self.timeout_seconds = self.DEFAULT_TIMEOUT
        
    def _save_audio_to_temp_file(self, audio_buffer):
        """将音频数据保存到临时WAV文件"""
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.wav')
        try:
            # 重置缓冲区位置到开始
            audio_buffer.seek(0)
            temp_file.write(audio_buffer.read())
            temp_file.flush()
            return temp_file.name
        finally:
            temp_file.close()

    @timeout_decorator(DEFAULT_TIMEOUT)
    def _call_whisper_cpp(self, wav_file):
        """调用本地whisper.cpp进行转录"""
        # 创建临时文件作为输出前缀
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            prefix = tmp.name
        
        try:
            # 部分 Windows 版 whisper-cli 无法解析含中文的绝对模型路径。
            # 让 Windows 设置工作目录，CLI 只需处理模型文件名。
            cwd = os.path.dirname(self.model_path) if os.name == "nt" else None
            model_path = os.path.basename(self.model_path) if cwd else self.model_path

            # 构建命令
            cmd = [
                self.whisper_cli_path,
                "-m", model_path,
                "-f", wav_file,
                "-l", "auto",          # 自动检测中/英/粤
                "-fa",                 # Flash-Attention
                "--beam-size", "5", 
                "--best-of", "5",
                "-ojf",                # verbose JSON
                "-of", prefix, 
                "--no-prints",
            ]
            
            logger.info(f"执行whisper.cpp命令: {' '.join(cmd)}")
            
            # 执行命令
            subprocess.run(
                cmd, cwd=cwd, check=True, capture_output=True,
                text=True, encoding="utf-8", errors="replace",
            )
            
            # 读取JSON结果文件
            json_file = prefix + ".json"
            if not os.path.exists(json_file):
                raise FileNotFoundError(f"输出JSON文件未找到: {json_file}")
            
            # 使用latin1编码读取JSON文件
            data = None
            try:
                with open(json_file, encoding="latin1") as f:
                    data = json.load(f)
                logger.info("成功使用 latin1 编码读取文件")
            except (UnicodeDecodeError, json.JSONDecodeError) as e:
                logger.warning(f"使用 latin1 编码失败: {e}")
                logger.info("尝试以二进制方式读取...")
                with open(json_file, "rb") as f:
                    content = f.read()
                    try:
                        content_str = content.decode("latin1", errors="replace")
                        data = json.loads(content_str)
                    except json.JSONDecodeError as e:
                        logger.error(f"JSON解析失败: {e}")
                        logger.error(f"文件内容预览: {content[:500]}")
                        raise
            
            # 从转录结果中提取纯文字
            full_txt = ""
            if "transcription" in data:
                segments = data["transcription"]
                if isinstance(segments, list):
                    text_parts = []
                    for seg in segments:
                        if "text" in seg:
                            text = seg["text"]
                            # 修复编码问题：将latin1编码的字符串重新解码为UTF-8
                            try:
                                if isinstance(text, str):
                                    text = text.encode('latin1').decode('utf-8')
                            except (UnicodeEncodeError, UnicodeDecodeError):
                                pass
                            text_parts.append(text)
                    full_txt = "".join(text_parts)
            
            return full_txt.strip()
            
        finally:
            # 清理临时文件
            try:
                os.unlink(prefix)
                if os.path.exists(prefix + ".json"):
                    os.unlink(prefix + ".json")
                if os.path.exists(prefix + ".txt"):
                    os.unlink(prefix + ".txt")
            except Exception as e:
                logger.warning(f"清理临时文件失败: {e}")

    def process_audio(self, audio_buffer):
        """用本地 whisper.cpp 转录一段 WAV 音频。

        Returns:
            tuple: (结果文本, 错误信息)
            - 如果成功，错误信息为 None
            - 如果失败，结果文本为 None
        """
        wav_file = None
        try:
            start_time = time.time()
            
            logger.info("正在使用本地 whisper.cpp 处理音频...")

            # 保存音频到临时文件用于处理
            wav_file = self._save_audio_to_temp_file(audio_buffer)
            
            # 调用whisper.cpp进行转录
            result = self._call_whisper_cpp(wav_file)
            
            logger.info(f"本地处理成功, 耗时: {time.time() - start_time:.1f}秒")
            logger.info(f"转录结果: {result}")
            return result, None

        except TimeoutError:
            error_msg = f"❌ 本地处理超时 ({self.timeout_seconds}秒)"
            logger.error(error_msg)
            return None, error_msg
        except Exception as e:
            error_msg = f"❌ {str(e)}"
            logger.error(f"本地音频处理错误: {str(e)}", exc_info=True)
            return None, error_msg
        finally:
            # 清理临时WAV文件（注意：这里只删除用于处理的临时文件，不删除存档文件）
            if wav_file and os.path.exists(wav_file):
                try:
                    os.unlink(wav_file)
                    logger.debug(f"清理临时处理文件: {wav_file}")
                except Exception as e:
                    logger.warning(f"清理临时WAV文件失败: {e}")
            
            # 显式关闭字节流
            try:
                audio_buffer.close()
            except Exception:
                pass 
