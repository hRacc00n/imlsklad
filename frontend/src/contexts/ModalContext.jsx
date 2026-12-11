import { createContext, useContext, useState } from 'react';

const ModalContext = createContext(null);

export function ModalProvider({ children }) {
  const [isOpen, setIsOpen] = useState(false);
  const [task, setTask] = useState(null);
  const [taskType, setTaskType] = useState(null);
  const [actions, setActions] = useState({});

  // Состояние для формы создания/редактирования личной задачи
  const [isTaskFormOpen, setIsTaskFormOpen] = useState(false);
  const [taskFormCallback, setTaskFormCallback] = useState(null);
  const [editingTask, setEditingTask] = useState(null);

  // Состояние для формы создания/редактирования новости
  const [isNewsFormOpen, setIsNewsFormOpen] = useState(false);
  const [newsFormCallback, setNewsFormCallback] = useState(null);
  const [editingNews, setEditingNews] = useState(null);

  const openModal = (taskData, type, modalActions = {}) => {
    setTask(taskData);
    setTaskType(type);
    setActions(modalActions);
    setIsOpen(true);
  };

  const closeModal = () => {
    setIsOpen(false);
    setTask(null);
    setTaskType(null);
    setActions({});
  };

  const updateTask = (updatedTask) => {
    setTask(updatedTask);
  };

  // Методы для формы создания/редактирования личной задачи
  const openTaskForm = (callback = null, initialTask = null) => {
    setTaskFormCallback(() => callback);
    setEditingTask(initialTask);
    setIsTaskFormOpen(true);
  };

  const closeTaskForm = () => {
    setIsTaskFormOpen(false);
    setTaskFormCallback(null);
    setEditingTask(null);
  };

  // Методы для формы создания/редактирования новости
  const openNewsForm = (callback = null, initialNews = null) => {
    setNewsFormCallback(() => callback);
    setEditingNews(initialNews);
    setIsNewsFormOpen(true);
  };

  const closeNewsForm = () => {
    setIsNewsFormOpen(false);
    setNewsFormCallback(null);
    setEditingNews(null);
  };

  return (
    <ModalContext.Provider value={{
      isOpen,
      task,
      taskType,
      actions,
      openModal,
      closeModal,
      updateTask,
      // Форма личной задачи
      isTaskFormOpen,
      editingTask,
      openTaskForm,
      closeTaskForm,
      taskFormCallback,
      // Форма новости
      isNewsFormOpen,
      editingNews,
      openNewsForm,
      closeNewsForm,
      newsFormCallback,
    }}>
      {children}
    </ModalContext.Provider>
  );
}

export function useModal() {
  const context = useContext(ModalContext);
  if (!context) {
    throw new Error('useModal must be used within ModalProvider');
  }
  return context;
}
